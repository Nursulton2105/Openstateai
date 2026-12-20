"""
data/ papkadagi CSV fayllarni o'qish.

Fayl tuzilishi oldindan noma'lum bo'lgani uchun:
  * kodlash (utf-8 / cp1251 / utf-16) va ajratgich (, ; tab |) avtomatik aniqlanadi;
  * sarlavha qatori birinchi 25 qator ichidan topiladi (rasmiy shakllarda sarlavha tepada bo'lmasligi mumkin);
  * ustunlar o'zbek (lotin/kirill), rus va ingliz nomlari bo'yicha taniladi;
  * kerak bo'lsa data/sources.json orqali qo'lda moslashtirish mumkin.
"""
import csv
import io
import json
from pathlib import Path

from .textutils import (norm_header, parse_amount, parse_date, extract_stir,
                        clean_stir, strip_stir_from_name, name_key)

csv.field_size_limit(10 ** 8)

# --- Ustun taxalluslari (norm_header ko'rinishida) -------------------------------------------
ALIASES = {
    'contracts': {
        'buyer':        ['buyurtmachinomi', 'buyurtmachi', 'zakazchik', 'customer', 'buyer', 'xaridor',
                         'tashkilot', 'organization', 'orgname', 'buyurtmachitashkilot'],
        'buyer_stir':   ['buyurtmachistir', 'buyurtmachiinn', 'zakazchikinn', 'customerinn', 'buyerstir',
                         'buyerinn', 'buyurtmachitin', 'customertin'],
        'supplier':     ['etkazibberuvchi', 'yetkazibberuvchi', 'ijrochi', 'postavshik', 'supplier',
                         'sotuvchi', 'vendor', 'kontragent', 'pudratchi', 'gfolib', 'golib', 'winner',
                         'etkazibberuvchinomi', 'yetkazibberuvchinomi'],
        'supplier_stir': ['etkazibberuvchistir', 'yetkazibberuvchistir', 'ijrochistir', 'postavshikinn',
                          'supplierstir', 'supplierinn', 'sotuvchistir', 'pudratchistir', 'suppliertin'],
        'subject':      ['predmeti', 'predmet', 'mahsulot', 'tovar', 'nomi', 'xaridpredmeti', 'subject',
                         'product', 'item', 'description', 'tavsif', 'lotnomi', 'shartnomapredmeti',
                         'naimenovanie'],
        'method':       ['xaridusuli', 'usuli', 'tur', 'turi', 'method', 'sposob', 'xaridturi',
                         'xaridamalgaoshirishasosi', 'asosi', 'kategoriyasi', 'kategoriya', 'tenderturi'],
        'date':         ['shartnomasanasi', 'sana', 'sanasi', 'date', 'data', 'shartnomatuzilgansana',
                         'tuzilgansana', 'tuzilganvaqt', 'contractdate', 'shartnomaraqamivasanasi'],
        'contract_no':  ['shartnomaraqami', 'shartnomaraqamivasanasi', 'contractno',
                         'contractnumber', 'nomer', 'raqami', 'lotraqami'],
        'amount':       ['shartnomaqiymati', 'xaridamalgaoshirilganqiymat', 'yakuniyqiymat', 'yakuniynarx',
                         'qiymati', 'qiymat', 'summa', 'amount', 'sum', 'narxi', 'narx', 'price',
                         'totalamount', 'contractamount', 'jamisumma', 'jami'],
        'start_amount': ['boshlangichqiymat', 'boshlangichnarx', 'xaridboshlangichqiymati',
                         'startprice', 'startamount', 'initialprice', 'nachalnayacena', 'bazaviynarx'],
    },
    'blacklist': {
        'name':   ['nomi', 'tashkilotnomi', 'korxonanomi', 'kompaniya', 'ijrochi', 'etkazibberuvchi',
                   'yetkazibberuvchi', 'name', 'naimenovanie', 'subyekt', 'qatnashchi', 'fio', 'fish'],
        'stir':   ['stir', 'inn', 'tin', 'stirraqami', 'innraqami'],
        'reason': ['sabab', 'asos', 'izoh', 'reason', 'sababi', 'asosi', 'primechanie', 'qaror'],
        'date':   ['sana', 'sanasi', 'date', 'kiritilgansana', 'reestrgakiritilgansana'],
    },
    'openness': {
        'name':  ['tashkilotnomi', 'tashkilot', 'nomi', 'organization', 'name', 'davlatorgani', 'organ',
                  'idoranomi', 'idora'],
        'stir':  ['stir', 'inn', 'tin'],
        'score': ['ball', 'balli', 'jamiball', 'ochiqlikindeksi', 'ochiqlikballi', 'indeks', 'index',
                  'score', 'natija', 'foiz', 'reyting', 'umumiyball', 'total'],
        'rank':  ['orin', 'oirni', 'rank', 'joy', 'reytingorni', 'orni', 'tr', 'nomer'],
    },
    'civil': {
        'party_a':   ['buyurtmachi', 'tashkilot', 'taraf1', 'tarafa', 'sotuvchi', 'party1', 'organization',
                      'nomi', 'korxona', 'bitimtarafi'],
        'party_b':   ['xaridor', 'taraf2', 'tarafb', 'ikkinchitaraf', 'kontragent', 'party2',
                      'yetkazibberuvchi', 'etkazibberuvchi', 'ijrochi', 'fuqaro'],
        'stir_a':    ['stir', 'inn', 'stirraqami', 'buyurtmachistir', 'tashkilotstir'],
        'stir_b':    ['kontragentstir', 'xaridorstir', 'taraf2stir', 'ijrochistir', 'etkazibberuvchistir',
                      'yetkazibberuvchistir'],
        'amount':    ['summa', 'qiymati', 'qiymat', 'amount', 'bitimsummasi', 'narxi', 'jami'],
        'date':      ['sana', 'sanasi', 'date', 'bitimsanasi'],
    },
}

REQUIRED = {
    'contracts': ['supplier', 'amount'],
    'blacklist': ['name'],
    'openness': ['name', 'score'],
    'civil': [],
}


# data/ papkadagi fayllar nomi kodda qat'iy yozilgan: papkani o'zingiz to'ldirasiz.
FILE_ROLES = {
    'shartnomalar_uz-v2.csv': 'contracts',
    'shartnomalar.csv': 'contracts',
    '6-001-0016 (1).csv': 'contracts',
    'civil_deals_report.csv': 'civil',
    'insofsiz_ijrochilar_reestri.csv': 'blacklist',
    'openness_index_organizations.csv': 'openness',
}
FILE_DESCRIPTIONS = {
    'shartnomalar_uz-v2.csv': "Davlat xaridlari / shartnomalar (v2)",
    'shartnomalar.csv': "Davlat xaridlari / shartnomalar",
    '6-001-0016 (1).csv': "PF-6247 shakli bo'yicha xaridlar",
    'civil_deals_report.csv': "Fuqaroviy bitimlar hisoboti",
    'insofsiz_ijrochilar_reestri.csv': "Insofsiz ijrochilar reestri",
    'openness_index_organizations.csv': "Tashkilotlar ochiqlik indeksi",
}


def detect_role(filename):
    if filename in FILE_ROLES:
        return FILE_ROLES[filename]
    f = filename.lower()
    if 'insof' in f or 'blacklist' in f or 'reestr' in f:
        return 'blacklist'
    if 'openness' in f or 'ochiqlik' in f:
        return 'openness'
    if 'civil' in f or 'fuqaro' in f:
        return 'civil'
    return 'contracts'


def read_rows(path):
    """CSV'ni (encoding, delimiter) avtomatik aniqlab, qatorlar ro'yxati sifatida qaytaradi."""
    raw = Path(path).read_bytes()
    text, enc = None, None
    for e in ('utf-8-sig', 'utf-16', 'cp1251', 'latin-1'):
        try:
            text = raw.decode(e)
            enc = e
            break
        except (UnicodeDecodeError, UnicodeError):
            continue
    sample = text[:20000]
    try:
        delim = csv.Sniffer().sniff(sample, delimiters=',;\t|').delimiter
    except csv.Error:
        delim = max(',;\t|', key=lambda d: sample.count(d))
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    return [r for r in reader if any(c.strip() for c in r)], enc, delim


def _match_columns(header, role, overrides=None):
    """Sarlavhani maydonlarga moslaydi: aniq mos → boshlanishi → ichida mavjud."""
    normed = [norm_header(h) for h in header]
    mapping, used = {}, set()
    overrides = overrides or {}
    for field, col_name in overrides.items():
        for i, h in enumerate(header):
            if h.strip() == col_name.strip():
                mapping[field] = i
                used.add(i)
    for field, aliases in ALIASES[role].items():
        if field in mapping:
            continue
        found = None
        for stage in (0, 1, 2):
            for alias in aliases:
                for i, n in enumerate(normed):
                    if i in used or not n:
                        continue
                    ok = (n == alias) if stage == 0 else n.startswith(alias) if stage == 1 else (alias in n and len(alias) >= 4)
                    if ok:
                        # STIR ustuni ism maydoniga tushib ketmasin
                        if 'stir' not in field and ('stir' in n or n.endswith('inn')) and 'va' not in n:
                            continue
                        found = i
                        break
                if found is not None:
                    break
            if found is not None:
                break
        if found is not None:
            mapping[field] = found
            used.add(found)
    return mapping


def find_header(rows, role, overrides=None):
    best, best_idx, best_map = -1, 0, {}
    for idx in range(min(25, len(rows))):
        m = _match_columns(rows[idx], role, overrides)
        score = len(m) + (3 if all(k in m for k in REQUIRED[role]) else 0)
        if score > best:
            best, best_idx, best_map = score, idx, m
    return best_idx, best_map


def load_sources_config(data_dir):
    p = Path(data_dir) / 'sources.json'
    if p.exists():
        try:
            return json.loads(p.read_text(encoding='utf-8'))
        except Exception:
            return {}
    return {}


def iter_file(path, data_dir):
    """Fayldan (role, mapping, header, obyektlar generatori) qaytaradi."""
    cfg = load_sources_config(data_dir).get(Path(path).name, {})
    role = cfg.get('role') or detect_role(Path(path).name)
    rows, enc, delim = read_rows(path)
    if not rows:
        return role, {}, [], iter(()), {'encoding': enc, 'delimiter': delim}
    h_idx, mapping = find_header(rows, role, cfg.get('columns'))
    header = rows[h_idx]
    multiplier = float(cfg.get('multiplier', 1))

    def gen():
        for r in rows[h_idx + 1:]:
            def g(field):
                i = mapping.get(field)
                return r[i].strip() if i is not None and i < len(r) else ''
            yield role, g, multiplier

    return role, mapping, header, gen(), {'encoding': enc, 'delimiter': delim, 'header_row': h_idx + 1, 'rows': len(rows) - h_idx - 1}


# --- Qatorni normallashtirish ------------------------------------------------------------------

def build_contract(g, multiplier=1.0, source=''):
    buyer_raw, supplier_raw = g('buyer'), g('supplier')
    supplier_stir = clean_stir(g('supplier_stir')) or extract_stir(supplier_raw)
    buyer_stir = clean_stir(g('buyer_stir')) or extract_stir(buyer_raw)
    supplier = strip_stir_from_name(supplier_raw)
    buyer = strip_stir_from_name(buyer_raw)
    amount = parse_amount(g('amount')) * multiplier
    if not (supplier or supplier_stir) or amount <= 0:
        return None
    contract_no_raw = g('contract_no')
    return dict(
        buyer=buyer[:400], buyer_stir=buyer_stir, supplier=supplier[:400], supplier_stir=supplier_stir,
        subject=g('subject')[:600], method=g('method')[:200], contract_no=contract_no_raw[:100],
        date=parse_date(g('date')) or parse_date(contract_no_raw),
        amount=amount, start_amount=parse_amount(g('start_amount')) * multiplier, source_file=source,
    )


def build_blacklist(g, **_):
    name = strip_stir_from_name(g('name'))
    stir = clean_stir(g('stir')) or extract_stir(g('name'))
    if not (name or stir):
        return None
    return dict(name=name[:400], stir=stir, name_key=name_key(name), reason=g('reason'), date=g('date')[:50])


def build_openness(g, **_):
    name = g('name')
    score = parse_amount(g('score'))
    if not name or score <= 0 or score > 100:
        return None
    return dict(name=name[:400], name_key=name_key(name), stir=clean_stir(g('stir')), score=score,
                rank=int(parse_amount(g('rank'))) if g('rank') else 0)


def build_civil(g, multiplier=1.0, **_):
    a, b = strip_stir_from_name(g('party_a')), strip_stir_from_name(g('party_b'))
    sa = clean_stir(g('stir_a')) or extract_stir(g('party_a'))
    sb = clean_stir(g('stir_b')) or extract_stir(g('party_b'))
    if not (a or b or sa or sb):
        return None
    return dict(party_a=a[:400], party_b=b[:400], stir_a=sa, stir_b=sb,
                amount=parse_amount(g('amount')) * multiplier, date=parse_date(g('date')))


BUILDERS = {'contracts': build_contract, 'blacklist': build_blacklist,
            'openness': build_openness, 'civil': build_civil}
