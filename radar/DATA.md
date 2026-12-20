# data/ papka

Ochiq manbalardan yuklab olingan CSV fayllarni **shu papkaga** joylang:

| Fayl | Nima |
|---|---|
| `shartnomalar_uz-v2.csv`, `shartnomalar.csv` | Shartnomalar (etender/xarid.uzex.uz, data.egov.uz) |
| `6-001-0016 (1).csv` | PF-6247 shakli bo'yicha xaridlar |
| `civil_deals_report.csv` | Fuqaroviy bitimlar hisoboti |
| `insofsiz_ijrochilar_reestri.csv` | Insofsiz ijrochilar reestri |
| `openness_index_organizations.csv` | Tashkilotlar ochiqlik indeksi |

Fayl turi **fayl nomidan** aniqlanadi (`insofsiz`→reestr, `openness`→ochiqlik, `civil`→fuqaroviy, qolganlari→shartnoma).

```bash
python manage.py import_data --check   # qaysi ustun qanday taniganini ko'rsatadi
python manage.py import_data           # bazaga yuklaydi va signallarni hisoblaydi
```

Ustun noto'g'ri tanilsa yoki summa «ming so'm»da bo'lsa — `sources.example.json` ni `sources.json` ga nusxalab to'ldiring.

## Sintetik demo ma'lumot (haqiqiy emas!)
`data_demo/` papkada ochiqlik indeksiga mos **o'ylab topilgan** shartnomalar bor (STIR lar `9` bilan boshlanadi).
```bash
python manage.py generate_demo_data            # data_demo/ ni qayta yaratadi (--seed bilan boshqacha variant)
python manage.py import_data --dir data_demo   # demo ma'lumotni yuklaydi
```
Haqiqiy ma'lumotga o'tish: fayllarni `data/` ga qo'yib `python manage.py import_data` (demo ma'lumotlar o'chirilib, almashtiriladi).
