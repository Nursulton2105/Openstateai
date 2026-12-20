"""
SINTETIK (o'ylab topilgan) demo ma'lumot yaratadi — haqiqiy shartnomalar EMAS.

Buyurtmachi nomlari ochiqlik indeksi faylidan olinadi, shuning uchun scatter plotlarda
ochiqlik bilan bog'lanadi. Xulq-atvor ehtimoli ochiqlik ballga teskari bog'langan:
ochiqlik past bo'lsa — bitta kompaniyaga bog'lanish, bo'laklash, reestrdagi kompaniyalar ko'proq.
Barcha STIR lar '9' bilan boshlanadi (haqiqiy STIR lar bilan adashmasligi uchun).

    python manage.py generate_demo_data
    python manage.py import_data --dir data_demo
"""
import csv
import math
import random
import re
from datetime import date, timedelta
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

SUBJECTS = [  # (predmet, bazaviy summa so'm)
    ("Kanselyariya buyumlari", 18_000_000), ("Ofis qog'ozi A4", 25_000_000), ("Kompyuter jihozlari", 220_000_000),
    ("Printer va kartridjlar", 60_000_000), ("Avtomobil shinalari", 90_000_000), ("Yoqilg'i (benzin AI-92)", 400_000_000),
    ("Qurilish materiallari", 500_000_000), ("Yo'l ta'mirlash ishlari", 2_500_000_000), ("Bino kapital ta'miri", 3_500_000_000),
    ("Tibbiy jihozlar", 900_000_000), ("Dori-darmonlar", 350_000_000), ("Oziq-ovqat mahsulotlari", 150_000_000),
    ("Mebel jihozlari", 120_000_000), ("Konditsioner va isitish tizimlari", 180_000_000), ("Dasturiy ta'minot litsenziyasi", 300_000_000),
    ("Axborot xavfsizligi xizmati", 450_000_000), ("Tozalash xizmatlari", 70_000_000), ("Qo'riqlash xizmatlari", 110_000_000),
    ("Elektr jihozlari", 140_000_000), ("Transport xizmatlari", 160_000_000), ("Reklama va poligrafiya", 45_000_000),
    ("Maslahat xizmatlari", 280_000_000), ("Laboratoriya reaktivlari", 210_000_000), ("Sport jihozlari", 85_000_000),
    ("O'quv qo'llanmalari", 55_000_000),
]
METHODS = ["Tender", "Eng yaxshi taklifni tanlash", "Elektron do'kon", "Auksion", "To'g'ridan-to'g'ri shartnoma"]
SYL = ["al", "far", "bek", "tosh", "nur", "sam", "ark", "ziy", "or", "bar", "kon", "mir", "tex", "ran", "sol", "dil", "gul", "vat", "orient", "sky", "meg", "pro", "tera", "novo", "lux", "uz", "asia", "grand", "zar", "sirdar"]
SUFFIX = ["Trade", "Servis", "Invest", "Grupp", "Texno", "Stroy", "Logistik", "Market", "Plyus", "Sanoat"]
FORM = ["MCHJ", "MCHJ", "MCHJ", "XK", "YaTT"]


def fake_company(rng):
    return f"{rng.choice(SYL).capitalize()}{rng.choice(SYL)} {rng.choice(SUFFIX)} {rng.choice(FORM)}"


def org_kind(name):
    n = name.lower()
    if n.startswith(('ао', 'акб', 'ук', 'ооо', 'гуп')) or 'комбинат' in n or 'банк' in n:
        return 'company'
    if 'министер' in n:
        return 'ministry'
    if 'хокимият' in n:
        return 'hokimiyat'
    return 'agency'


KIND_MU = {'company': 11.0, 'ministry': 10.6, 'hokimiyat': 10.8, 'agency': 9.9}  # log10 so'm


class Command(BaseCommand):
    help = "Ochiqlik indeksiga mos SINTETIK demo CSV fayllarni yaratadi (data_demo/)."

    def add_arguments(self, parser):
        parser.add_argument('--out', default=str(Path(settings.BASE_DIR) / 'data_demo'))
        parser.add_argument('--openness', default=None)
        parser.add_argument('--seed', type=int, default=2026)

    def handle(self, *args, **o):
        rng = random.Random(o['seed'])
        out = Path(o['out'])
        out.mkdir(parents=True, exist_ok=True)
        src = Path(o['openness'] or out / 'openness_index_organizations.csv')
        orgs = []
        with open(src, encoding='utf-8-sig', newline='') as f:
            for r in csv.DictReader(f):
                try:
                    orgs.append((r['organization'].strip(), float(r['score'])))
                except (KeyError, ValueError):
                    continue
        if not orgs:
            self.stderr.write("Ochiqlik fayli o'qilmadi (rank, organization, score ustunlari kerak).")
            return

        def stir():
            return '9' + ''.join(str(rng.randint(0, 9)) for _ in range(8))

        # --- yetkazib beruvchilar ---
        sups = []
        used = set()
        while len(sups) < 170:
            nm = fake_company(rng)
            if nm in used:
                continue
            used.add(nm)
            sups.append((nm, stir()))
        blacklisted = sups[:12]            # reestrdagilar
        regular = sups[12:]
        bl_rows = [(i + 1, n, s, (date(2024, 1, 1) + timedelta(days=rng.randint(0, 600))).strftime('%d.%m.%Y'),
                    rng.choice(["Shartnoma majburiyatlarini bajarmagan", "Sifatsiz mahsulot yetkazgan",
                                "Muddatni buzgan", "Soxta hujjat taqdim etgan"])) for i, (n, s) in enumerate(blacklisted)]

        rows = []   # (buyer, buyer_stir, supplier, supplier_stir, subject, method, no, date, amount, start)
        counter = 0
        hidden = set(rng.sample([n for n, sc in orgs if sc >= 80], 5))   # ochiq ko'rinadi, lekin muammoli
        for name, score in orgs:
            kind = org_kind(name)
            b_stir = stir()
            p_bad = min(0.95, max(0.03, (74 - score) / 38) * rng.uniform(0.35, 1.25))   # ochiqlik pastroq → ehtimol yuqori (shovqin bilan)
            if name in hidden:
                p_bad = rng.uniform(0.5, 0.7)
            total_target = 10 ** (rng.gauss(KIND_MU[kind], 0.45) + (0.15 if p_bad > 0.5 else 0))
            n_contracts = int(max(12, min(110, rng.gauss(34 + 40 * p_bad, 14))))
            mean = total_target / n_contracts
            pool = rng.sample(regular, rng.randint(6, 28))
            dominant = rng.choice(pool) if rng.random() < p_bad else None
            dom_share = rng.uniform(0.65, 0.95)
            uses_bl = rng.random() < p_bad * 0.8
            bl_pick = rng.sample(blacklisted, rng.randint(1, 2)) if uses_bl else []
            rounding = rng.random() < p_bad * 0.7
            no_disc = rng.random() < p_bad * 0.8
            splitting = rng.random() < p_bad * 0.9

            def add(sup, subj, base, d, method, split_burst=False):
                nonlocal counter
                counter += 1
                amt = base * rng.lognormvariate(0, 0.35)
                start = amt * (1.0 if (no_disc and method in METHODS[:4]) else rng.uniform(1.02, 1.22))
                if rounding and rng.random() < 0.85:
                    amt = round(amt / 1_000_000) * 1_000_000 or 1_000_000
                    start = max(amt, round(start / 1_000_000) * 1_000_000)
                rows.append((name, b_stir, sup[0], sup[1], subj, method, f"{counter:06d}/{d:%y}", d, round(amt), round(start)))

            for _ in range(n_contracts):
                subj, base0 = rng.choice(SUBJECTS)
                base = max(1_500_000, min(mean * rng.uniform(0.3, 1.8), base0 * rng.uniform(0.4, 2.5) * (mean / 1e8) ** 0.25))
                d = date(2024, 1, 1) + timedelta(days=rng.randint(0, 720))
                r = rng.random()
                if bl_pick and r < 0.10:
                    sup = rng.choice(bl_pick)
                elif dominant and r < dom_share:
                    sup = dominant
                else:
                    sup = rng.choice(pool)
                method = rng.choices(METHODS, [4, 3, 3, 1, 2])[0]
                if rng.random() < p_bad * 0.04:      # narx anomaliyasi
                    base *= rng.uniform(15, 40)
                add(sup, subj, base, d, method)

            if splitting:                              # 1–3 ta bo'laklash epizodi
                for _ in range(rng.randint(1, 3)):
                    sup = dominant or rng.choice(pool)
                    subj, base0 = rng.choice(SUBJECTS)
                    d0 = date(2024, 1, 1) + timedelta(days=rng.randint(0, 690))
                    piece = rng.choice([48, 95, 190, 380]) * 1_000_000 * rng.uniform(0.92, 1.0)
                    for k in range(rng.randint(3, 6)):
                        add(sup, subj, piece, d0 + timedelta(days=rng.randint(0, 18)), "To'g'ridan-to'g'ri shartnoma")

        # --- yozish: uchta shartnoma fayli, uch xil format ---
        rng.shuffle(rows)
        n = len(rows)
        part1, part2, part3 = rows[:int(n * .5)], rows[int(n * .5):int(n * .8)], rows[int(n * .8):]

        with open(out / 'shartnomalar.csv', 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f, delimiter=';')
            w.writerow(["T/r", "Buyurtmachi nomi", "Buyurtmachi STIR", "Predmeti", "Xarid usuli", "Shartnoma raqami",
                        "Shartnoma sanasi", "Etkazib beruvchi nomi", "Etkazib beruvchi STIR", "Boshlang'ich qiymat", "Shartnoma qiymati"])
            for i, r in enumerate(part1, 1):
                w.writerow([i, r[0], r[1], r[4], r[5], r[6], r[7].strftime('%d.%m.%Y'), r[2], r[3], f"{r[9]:,}".replace(',', ' '), f"{r[8]:,}".replace(',', ' ')])

        with open(out / 'shartnomalar_uz-v2.csv', 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f)
            w.writerow(["Buyurtmachi", "Buyurtmachi STIR", "Yetkazib beruvchi", "Yetkazib beruvchi STIR", "Predmeti", "Sana", "Qiymati"])
            for r in part2:
                w.writerow([r[0], r[1], r[2], r[3], r[4], r[7].isoformat(), r[8]])

        with open(out / '6-001-0016 (1).csv', 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f, delimiter=';')
            w.writerow(["PF-6247 shakli. To'g'ridan-to'g'ri shartnomalar bo'yicha davlat xaridlari to'g'risida MA'LUMOTLAR"])
            w.writerow([])
            w.writerow(["T/r", "Buyurtmachi", "Buyurtmachi STIR raqami", "Predmeti", "Etkazib beruvchi nomi va STIR raqami",
                        "Shartnoma raqami va sanasi", "Shartnoma qiymati (ming so'mda)"])
            for i, r in enumerate(part3, 1):
                w.writerow([i, r[0], r[1], r[4], f"{r[2]} {r[3]}", f"{r[6]} {r[7]:%d.%m.%Y}", f"{r[8] / 1000:.0f}"])
        (out / 'sources.json').write_text(
            '{\n  "6-001-0016 (1).csv": {"role": "contracts", "multiplier": 1000}\n}\n', encoding='utf-8')

        with open(out / 'insofsiz_ijrochilar_reestri.csv', 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f)
            w.writerow(["№", "Nomi", "STIR", "Reestrga kiritilgan sana", "Sababi"])
            w.writerows(bl_rows)

        with open(out / 'civil_deals_report.csv', 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f)
            w.writerow(["Tashkilot", "STIR", "Kontragent", "Kontragent STIR", "Summa", "Sana"])
            sample_orgs = rng.sample(rows, min(60, len(rows)))
            for r in sample_orgs:
                w.writerow([r[0], r[1], r[2], r[3], rng.randint(5, 900) * 1_000_000, (date(2024, 1, 1) + timedelta(days=rng.randint(0, 720))).strftime('%d.%m.%Y')])

        self.stdout.write(self.style.SUCCESS(
            f"Sintetik ma'lumot: {n} shartnoma, {len(orgs)} tashkilot, {len(sups)} kompaniya, {len(blacklisted)} reestrda → {out}"))
