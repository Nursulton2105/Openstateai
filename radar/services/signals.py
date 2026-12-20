"""
Radar signallari — faqat ochiq manbalardan (data/ papkadagi CSV) olingan ma'lumotlarga asoslanadi.

MUHIM: signal — ayblov emas, balki "qo'shimcha tekshirish kerak" degan belgi.
Har bir qoidaning chegarasi THRESHOLDS ichida, xohlasangiz o'zgartirishingiz mumkin.
"""
import statistics
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from math import log

from django.db import transaction

from radar.models import (Contract, BlacklistEntry, OpennessEntry, CivilDeal, Signal,
                          OrgProfile, SupplierProfile)
from .textutils import name_key

THRESHOLDS = {
    'concentration_min_contracts': 5,
    'concentration_share': 0.60,         # bitta yetkazib beruvchi ulushi
    'splitting_window_days': 30,
    'splitting_min_contracts': 3,
    'splitting_max_cv': 0.35,            # summalar bir-biriga yaqinligi (variatsiya koeffitsiyenti)
    'outlier_min_group': 10,
    'outlier_mad_z': 3.5,
    'outlier_min_ratio': 5.0,            # guruh medianasidan necha baravar katta
    'no_discount_min_contracts': 5,
    'no_discount_share': 0.70,
    'round_min_contracts': 5,
    'round_share': 0.80,
    'round_unit': 1_000_000,
    'low_openness_score': 55.0,
}

SEVERITY_BY_SCORE = [(80, 'critical'), (60, 'high'), (35, 'medium'), (0, 'low')]
SEVERITY_WEIGHT = {'critical': 35, 'high': 20, 'medium': 10, 'low': 4}


def _sev(score):
    for limit, name in SEVERITY_BY_SCORE:
        if score >= limit:
            return name
    return 'low'


def _soft(w):
    """Signal og'irliklari yig'indisini 0–100 ga silliq o'tkazadi (tez to'yinib qolmasligi uchun)."""
    from math import exp
    return round(100 * (1 - exp(-w / 90)), 1)


def fmt(n):
    return f"{float(n):,.0f}".replace(',', ' ')


def _buyer_key(c):
    return c['buyer_stir'] or name_key(c['buyer']) or '?'


def _supplier_key(c):
    return c['supplier_stir'] or name_key(c['supplier']) or '?'


def _load_contracts():
    fields = ['id', 'buyer', 'buyer_stir', 'supplier', 'supplier_stir', 'subject', 'method',
              'date', 'amount', 'start_amount']
    out = []
    for row in Contract.objects.values(*fields).iterator(chunk_size=5000):
        row['amount'] = float(row['amount'])
        row['start_amount'] = float(row['start_amount'])
        row['bkey'] = _buyer_key(row)
        row['skey'] = _supplier_key(row)
        out.append(row)
    return out


# --- Qoidalar -----------------------------------------------------------------------------------

def rule_blacklist(contracts):
    bl = list(BlacklistEntry.objects.all())
    stirs = {b.stir for b in bl if b.stir}
    names = {b.name_key: b for b in bl if b.name_key}
    by_stir = {b.stir: b for b in bl if b.stir}
    for c in contracts:
        entry = by_stir.get(c['supplier_stir']) if c['supplier_stir'] in stirs else names.get(name_key(c['supplier']))
        if not entry:
            continue
        reason = f" Reestrga kiritish sababi: {entry.reason[:200]}." if entry.reason else ''
        yield dict(kind='blacklist', score=95, contract_id=c['id'], buyer=c['buyer'], supplier=c['supplier'],
                   supplier_stir=c['supplier_stir'], amount=c['amount'],
                   title=f"Insofsiz ijrochilar reestridagi kompaniya bilan shartnoma: {c['supplier'][:80]}",
                   detail=f"{c['buyer'][:100]} tashkiloti reestrda turgan kompaniya bilan {fmt(c['amount'])} so'mlik shartnoma tuzgan.{reason}")


def rule_concentration(contracts):
    T = THRESHOLDS
    by_buyer = defaultdict(list)
    for c in contracts:
        by_buyer[c['bkey']].append(c)
    for bkey, items in by_buyer.items():
        if len(items) < T['concentration_min_contracts']:
            continue
        total = sum(i['amount'] for i in items)
        per_sup = defaultdict(float)
        names = {}
        for i in items:
            per_sup[i['skey']] += i['amount']
            names[i['skey']] = i['supplier']
        top_key, top_val = max(per_sup.items(), key=lambda kv: kv[1])
        share = top_val / total if total else 0
        if share >= T['concentration_share'] and len(per_sup) > 1 or (share >= 0.95 and len(items) >= 8):
            score = min(90, 40 + (share - T['concentration_share']) * 125 + min(len(items), 40) * 0.6)
            yield dict(kind='concentration', score=score, buyer=items[0]['buyer'], supplier=names[top_key],
                       supplier_stir=items[0]['supplier_stir'] if per_sup and len(per_sup) == 1 else '',
                       amount=top_val,
                       title=f"{items[0]['buyer'][:70]}: xaridlarning {share*100:.0f}% bitta kompaniyaga",
                       detail=f"{len(items)} ta shartnoma, jami {fmt(total)} so'm. Shundan {fmt(top_val)} so'm "
                              f"({share*100:.0f}%) «{names[top_key][:80]}» ga to'g'ri kelgan. Atigi {len(per_sup)} ta yetkazib beruvchi.")


def rule_splitting(contracts):
    T = THRESHOLDS
    groups = defaultdict(list)
    for c in contracts:
        if c['date']:
            groups[(c['bkey'], c['skey'])].append(c)
    window = timedelta(days=T['splitting_window_days'])
    for (bkey, skey), items in groups.items():
        if len(items) < T['splitting_min_contracts']:
            continue
        items.sort(key=lambda x: x['date'])
        i = 0
        flagged = set()
        for j in range(len(items)):
            while items[j]['date'] - items[i]['date'] > window:
                i += 1
            chunk = items[i:j + 1]
            if len(chunk) >= T['splitting_min_contracts'] and not flagged.intersection(id(x) for x in chunk):
                amts = [x['amount'] for x in chunk]
                mean = statistics.mean(amts)
                cv = statistics.pstdev(amts) / mean if mean else 1
                if cv <= T['splitting_max_cv']:
                    flagged.update(id(x) for x in chunk)
                    total = sum(amts)
                    score = min(85, 40 + len(chunk) * 6 + (T['splitting_max_cv'] - cv) * 40)
                    yield dict(kind='splitting', score=score, buyer=chunk[0]['buyer'], supplier=chunk[0]['supplier'],
                               supplier_stir=chunk[0]['supplier_stir'], amount=total, contract_id=chunk[0]['id'],
                               title=f"{len(chunk)} ta o'xshash shartnoma {T['splitting_window_days']} kun ichida",
                               detail=f"{chunk[0]['buyer'][:80]} → {chunk[0]['supplier'][:80]}: {chunk[0]['date']} dan "
                                      f"{chunk[-1]['date']} gacha {len(chunk)} ta shartnoma, summalari bir-biriga yaqin "
                                      f"(jami {fmt(total)} so'm). Bu bitta xaridni xarid chegarasidan pastga tushirish uchun "
                                      f"bo'laklash belgisi bo'lishi mumkin.")


def rule_price_outlier(contracts):
    T = THRESHOLDS
    groups = defaultdict(list)
    for c in contracts:
        k = name_key(c['subject'])[:40]
        if k:
            groups[k].append(c)
    for k, items in groups.items():
        if len(items) < T['outlier_min_group']:
            continue
        logs = [log(i['amount']) for i in items]
        med = statistics.median(logs)
        mad = statistics.median(abs(x - med) for x in logs) or 0.05
        for item, lv in zip(items, logs):
            z = 0.6745 * (lv - med) / mad
            ratio = item['amount'] / (2.718281828 ** med)
            if z >= T['outlier_mad_z'] and ratio >= T['outlier_min_ratio']:
                yield dict(kind='price_outlier', score=min(80, 40 + ratio * 1.5), contract_id=item['id'],
                           buyer=item['buyer'], supplier=item['supplier'], supplier_stir=item['supplier_stir'],
                           amount=item['amount'],
                           title=f"Odatdagidan {ratio:.0f} baravar katta shartnoma: {item['subject'][:60]}",
                           detail=f"Shu predmet bo'yicha {len(items)} ta shartnoma bor; mediana ≈ {fmt(2.718281828 ** med)} so'm, "
                                  f"bu shartnoma esa {fmt(item['amount'])} so'm. (Miqdor farqi ham sabab bo'lishi mumkin — "
                                  f"shartnomani tekshirib ko'ring.)")


def rule_no_discount(contracts):
    T = THRESHOLDS
    by_buyer = defaultdict(list)
    for c in contracts:
        if c['start_amount'] > 0:
            by_buyer[c['bkey']].append(c)
    for bkey, items in by_buyer.items():
        if len(items) < T['no_discount_min_contracts']:
            continue
        flat = [i for i in items if i['amount'] >= i['start_amount'] * 0.999]
        share = len(flat) / len(items)
        if share >= T['no_discount_share']:
            val = sum(i['amount'] for i in flat)
            yield dict(kind='no_discount', score=min(70, 30 + share * 40), buyer=items[0]['buyer'], amount=val,
                       title=f"{items[0]['buyer'][:70]}: g'oliblar boshlang'ich narxni pasaytirmagan",
                       detail=f"{len(items)} ta xariddan {len(flat)} tasida ({share*100:.0f}%) yakuniy narx boshlang'ich narxga teng "
                              f"yoki undan yuqori. Raqobat past bo'lganini ko'rsatishi mumkin.")


def rule_round_amount(contracts):
    T = THRESHOLDS
    groups = defaultdict(list)
    for c in contracts:
        groups[(c['bkey'], c['skey'])].append(c)
    for (bkey, skey), items in groups.items():
        if len(items) < T['round_min_contracts']:
            continue
        r = [i for i in items if i['amount'] % T['round_unit'] == 0]
        share = len(r) / len(items)
        if share >= T['round_share']:
            yield dict(kind='round_amount', score=min(45, 20 + len(items)), buyer=items[0]['buyer'],
                       supplier=items[0]['supplier'], supplier_stir=items[0]['supplier_stir'],
                       amount=sum(i['amount'] for i in r),
                       title=f"Bir xil yumaloq summalar: {items[0]['supplier'][:60]}",
                       detail=f"{items[0]['buyer'][:70]} bilan {len(items)} ta shartnomaning {share*100:.0f}% i "
                              f"{fmt(T['round_unit'])} so'mga karrali. Haqiqiy narxlar odatda yumaloq bo'lmaydi.")


def rule_civil_overlap(contracts):
    stirs = set()
    for d in CivilDeal.objects.values('stir_a', 'stir_b'):
        stirs.add(d['stir_a'])
        stirs.add(d['stir_b'])
    stirs.discard('')
    if not stirs:
        return
    seen = set()
    for c in contracts:
        s = c['supplier_stir']
        if s and s in stirs and s not in seen:
            seen.add(s)
            yield dict(kind='civil_overlap', score=30, supplier=c['supplier'], supplier_stir=s, buyer=c['buyer'],
                       amount=c['amount'], contract_id=c['id'],
                       title=f"Fuqaroviy bitimlar hisobotida ham uchraydi: {c['supplier'][:60]}",
                       detail="Bu yetkazib beruvchining STIR raqami fuqaroviy bitimlar hisobotida ham mavjud. "
                              "Ikki manbadagi ma'lumotlarni solishtirib ko'ring.")


def rule_low_openness(profiles):
    """Ochiqligi past (qizil zona) tashkilotlar orasida eng katta xaridlar."""
    T = THRESHOLDS
    scored = [p for p in profiles if p.openness_score is not None and p.total_value > 0]
    if len(scored) < 4:
        return
    vals = sorted(float(p.total_value) for p in scored)
    q3 = vals[int(len(vals) * 0.75)]
    for p in scored:
        if p.openness_score < T['low_openness_score'] and float(p.total_value) >= q3:
            yield dict(kind='low_openness', score=min(75, 40 + (T['low_openness_score'] - p.openness_score) * 0.8),
                       buyer=p.name, amount=float(p.total_value),
                       title=f"{p.name[:70]}: ochiqlik past ({p.openness_score:.1f}), xaridlar katta",
                       detail=f"Ochiqlik indeksi qizil zonada ({p.openness_score:.1f} ball), shu bilan birga jami xaridlar "
                              f"{fmt(p.total_value)} so'm — tashkilotlar orasida eng yuqori choraklardan biri.")


# --- Asosiy jarayon -----------------------------------------------------------------------------

def _match_openness(name, stir, oi_by_key, oi_by_stir, oi_keys):
    if stir and stir in oi_by_stir:
        return oi_by_stir[stir]
    k = name_key(name)
    if not k:
        return None
    if k in oi_by_key:
        return oi_by_key[k]
    for ok in oi_keys:
        if len(ok) >= 8 and len(k) >= 8 and (ok in k or k in ok):
            return oi_by_key[ok]
    return None


def build_profiles(contracts):
    OrgProfile.objects.all().delete()
    SupplierProfile.objects.all().delete()
    bl = list(BlacklistEntry.objects.all())
    bl_stirs = {b.stir for b in bl if b.stir}
    bl_names = {b.name_key for b in bl if b.name_key}

    oi = list(OpennessEntry.objects.all())
    oi_by_key = {o.name_key: o for o in oi}
    oi_by_stir = {o.stir: o for o in oi if o.stir}
    oi_keys = list(oi_by_key)

    orgs = defaultdict(list)
    sups = defaultdict(list)
    for c in contracts:
        orgs[c['bkey']].append(c)
        sups[c['skey']].append(c)

    org_objs = []
    for bkey, items in orgs.items():
        total = sum(i['amount'] for i in items)
        per = defaultdict(float)
        nm = {}
        for i in items:
            per[i['skey']] += i['amount']
            nm[i['skey']] = i['supplier']
        top_key, top_val = max(per.items(), key=lambda kv: kv[1])
        match = _match_openness(items[0]['buyer'], items[0]['buyer_stir'], oi_by_key, oi_by_stir, oi_keys)
        org_objs.append(OrgProfile(
            name=(items[0]['buyer'] or bkey)[:400], name_key=bkey[:400], stir=items[0]['buyer_stir'],
            contracts_count=len(items), suppliers_count=len(per), total_value=Decimal(str(round(total, 2))),
            top_supplier=nm[top_key][:400], top_share=top_val / total if total else 0,
            openness_score=match.score if match else None))
    OrgProfile.objects.bulk_create(org_objs, batch_size=1000)

    sup_objs = []
    for skey, items in sups.items():
        total = sum(i['amount'] for i in items)
        stir = next((i['supplier_stir'] for i in items if i['supplier_stir']), '')
        nk = name_key(items[0]['supplier'])
        sup_objs.append(SupplierProfile(
            name=items[0]['supplier'][:400], name_key=skey[:400], stir=stir, contracts_count=len(items),
            buyers_count=len({i['bkey'] for i in items}), total_value=Decimal(str(round(total, 2))),
            is_blacklisted=(stir in bl_stirs) or (nk in bl_names)))
    SupplierProfile.objects.bulk_create(sup_objs, batch_size=1000)
    return list(OrgProfile.objects.all())


@transaction.atomic
def run_all():
    """Barcha qoidalarni ishga tushiradi va natijani bazaga yozadi. Statistika qaytaradi."""
    Signal.objects.all().delete()
    contracts = _load_contracts()
    stats = {'contracts': len(contracts), 'signals': 0, 'by_kind': {}}
    if not contracts:
        OrgProfile.objects.all().delete()
        SupplierProfile.objects.all().delete()
        return stats

    profiles = build_profiles(contracts)

    rules = [rule_blacklist, rule_concentration, rule_splitting, rule_price_outlier,
             rule_no_discount, rule_round_amount, rule_civil_overlap]
    batch = []
    for rule in rules:
        for s in rule(contracts):
            batch.append(s)
    for s in rule_low_openness(profiles):
        batch.append(s)

    objs = []
    for s in batch:
        sc = round(float(s['score']), 1)
        objs.append(Signal(
            kind=s['kind'], severity=_sev(sc), score=sc, title=s['title'][:300], detail=s.get('detail', ''),
            buyer=(s.get('buyer') or '')[:400], supplier=(s.get('supplier') or '')[:400],
            supplier_stir=s.get('supplier_stir', ''), amount=Decimal(str(round(s.get('amount', 0), 2))),
            contract_id=s.get('contract_id')))
        stats['by_kind'][s['kind']] = stats['by_kind'].get(s['kind'], 0) + 1
    Signal.objects.bulk_create(objs, batch_size=2000)
    stats['signals'] = len(objs)

    # Profillarga risk ball
    org_risk, org_cnt = defaultdict(float), defaultdict(int)
    sup_risk, sup_cnt = defaultdict(float), defaultdict(int)
    for s in Signal.objects.values('buyer', 'supplier_stir', 'supplier', 'severity'):
        w = SEVERITY_WEIGHT[s['severity']]
        if s['buyer']:
            org_risk[name_key(s['buyer'])] += w
            org_cnt[name_key(s['buyer'])] += 1
        if s['supplier']:
            k = s['supplier_stir'] or name_key(s['supplier'])
            sup_risk[k] += w
            sup_cnt[k] += 1
    org_updates = []
    for p in OrgProfile.objects.all():
        k = p.stir or p.name_key
        keys = {name_key(p.name), k}
        r = sum(org_risk.get(x, 0) for x in keys if x)
        n = sum(org_cnt.get(x, 0) for x in keys if x)
        p.risk_score, p.signals_count = _soft(r), n
        org_updates.append(p)
    OrgProfile.objects.bulk_update(org_updates, ['risk_score', 'signals_count'], batch_size=1000)
    sup_updates = []
    for p in SupplierProfile.objects.all():
        r = sup_risk.get(p.stir or p.name_key, 0) + (40 if p.is_blacklisted else 0)
        p.risk_score = _soft(r)
        p.signals_count = sup_cnt.get(p.stir or p.name_key, 0)
        sup_updates.append(p)
    SupplierProfile.objects.bulk_update(sup_updates, ['risk_score', 'signals_count'], batch_size=1000)
    return stats
