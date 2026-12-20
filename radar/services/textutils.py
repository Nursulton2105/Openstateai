"""Matn, son va sana bilan ishlash yordamchilari (lotin/kirill, turli formatlar)."""
import re
from datetime import date, datetime

_CYR = {
    'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ё': 'yo', 'ж': 'j', 'з': 'z',
    'и': 'i', 'й': 'y', 'к': 'k', 'л': 'l', 'м': 'm', 'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r',
    'с': 's', 'т': 't', 'у': 'u', 'ф': 'f', 'х': 'x', 'ц': 's', 'ч': 'ch', 'ш': 'sh', 'щ': 'sh',
    'ъ': '', 'ы': 'i', 'ь': '', 'э': 'e', 'ю': 'yu', 'я': 'ya', 'ў': 'o', 'қ': 'q', 'ғ': 'g',
    'ҳ': 'h', 'ҷ': 'j',
}

# Tashkiliy-huquqiy shakllar — nomlarni solishtirishda tashlab yuboriladi
_LEGAL = {
    'mchj', 'ooo', 'xk', 'aj', 'ao', 'yatt', 'ip', 'chp', 'qk', 'dk', 'duk', 'uk', 'fx', 'mc',
    'oaj', 'zao', 'ltd', 'llc', 'ok', 'gup', 'dp', 'ooo', 'aoj', 'xj',
}


def translit(text):
    text = (text or '').lower()
    return ''.join(_CYR.get(ch, ch) for ch in text)


def norm_header(text):
    """Ustun nomini solishtirish uchun: kichik harf, lotin, faqat harf-raqam."""
    return re.sub(r'[^a-z0-9]+', '', translit(str(text)))


def name_key(text):
    """Tashkilot/kompaniya nomi uchun solishtirish kaliti."""
    t = translit(str(text or ''))
    t = re.sub(r'[\'`’‘ʻʼ"«»“”]', '', t)
    words = [w for w in re.split(r'[^a-z0-9]+', t) if w and w not in _LEGAL]
    return ''.join(words)


_STIR_RE = re.compile(r'(?<!\d)(\d{9})(?!\d)')


def extract_stir(text):
    m = _STIR_RE.search(str(text or ''))
    return m.group(1) if m else ''


def clean_stir(text):
    digits = re.sub(r'\D', '', str(text or ''))
    return digits if 9 <= len(digits) <= 14 else ''


def strip_stir_from_name(text):
    t = _STIR_RE.sub('', str(text or ''))
    return re.sub(r'\s+', ' ', t).strip(' ,;-/()')


def parse_amount(value):
    if value is None:
        return 0.0
    s = str(value).strip().replace('\u00a0', '').replace(' ', '')
    s = re.sub(r'[^\d,.\-]', '', s)
    if not s or s in '-.,':
        return 0.0
    if ',' in s and '.' in s:
        if s.rfind(',') > s.rfind('.'):
            s = s.replace('.', '').replace(',', '.')
        else:
            s = s.replace(',', '')
    elif ',' in s:
        if re.search(r',\d{1,2}$', s) and s.count(',') == 1:
            s = s.replace(',', '.')
        else:
            s = s.replace(',', '')
    elif s.count('.') > 1:
        s = s.replace('.', '')
    try:
        return float(s)
    except ValueError:
        return 0.0


_DATE_FORMATS = ('%d.%m.%Y', '%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y', '%Y.%m.%d', '%d.%m.%y', '%Y/%m/%d')
_DATE_RE = re.compile(r'(\d{4}[-./]\d{1,2}[-./]\d{1,2}|\d{1,2}[-./]\d{1,2}[-./]\d{2,4})')


def parse_date(value):
    s = str(value or '').strip()
    if not s:
        return None
    m = _DATE_RE.search(s)
    if not m:
        return None
    token = m.group(1)
    for fmt in _DATE_FORMATS:
        try:
            d = datetime.strptime(token, fmt).date()
            if 1990 <= d.year <= date.today().year + 1:
                return d
        except ValueError:
            continue
    return None
