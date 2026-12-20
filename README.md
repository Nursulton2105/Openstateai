# OpenState AI — Davlat xaridlari radari

Ochiq manbalar (etender.uzex.uz, xarid.uzex.uz, cooperation.uz, data.egov.uz, insofsiz ijrochilar reestri,
ochiqlik indeksi) asosida shubhali holatlarni avtomatik aniqlovchi **Radar** + avvalgi CleanState bo'limlari.

## Ishga tushirish
```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_data          # eski CleanState demo ma'lumotlari (ixtiyoriy)
# CSV fayllarni data/ ga qo'ying, so'ng:
python manage.py import_data --check
python manage.py import_data
python manage.py runserver
```
* `/` — eski OpenState AI dashboard (pastiga Radar xulosasi qo'shildi)
* `/radar/` — Radar: signallar, buyurtmachilar, yetkazib beruvchilar, scatter, manbalar
* `/analysis/` — Lifestyle tahlil + yangi tashkilotlar bo'yicha scatter

## Tuzilma
* `radar/` — yangi ilova (modellar, `services/loader.py` CSV o'qish, `services/signals.py` qoidalar)
* `templates/radar/` — yangi interfeys
* `data_demo/` — sintetik demo CSV (`generate_demo_data`); `data/` — haqiqiy CSV fayllar (bo'sh; o'zingiz joylaysiz). Fayl nomlari `radar/services/loader.py → FILE_ROLES` da yozilgan
* `radar/DATA.md`, `radar/sources.example.json` — ustun moslashtirish haqida
* `/analysis/` sahifasiga tashkilotlar bo'yicha scatter plot qo'shildi

Signal — ayblov emas, faqat qo'shimcha tekshiruv uchun belgi.
