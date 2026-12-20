from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from radar.models import Contract, BlacklistEntry, OpennessEntry, CivilDeal, ImportLog
from radar.services import loader, signals

MODELS = {'contracts': Contract, 'blacklist': BlacklistEntry, 'openness': OpennessEntry, 'civil': CivilDeal}


class Command(BaseCommand):
    help = "data/ papkadagi CSV fayllarni bazaga yuklaydi va radar signallarini hisoblaydi."

    def add_arguments(self, parser):
        parser.add_argument('--dir', default=str(Path(settings.BASE_DIR) / 'data'))
        parser.add_argument('--check', action='store_true', help="Faqat ustunlar qanday tanilganini ko'rsatadi")
        parser.add_argument('--no-signals', action='store_true')

    def handle(self, *args, **opts):
        data_dir = Path(opts['dir'])
        files = sorted(p for p in data_dir.glob('*') if p.suffix.lower() in ('.csv', '.tsv', '.txt'))
        if not files:
            self.stdout.write(self.style.WARNING(
                f"{data_dir} ichida CSV fayl topilmadi. Fayllarni data/ papkaga qo'ying va qayta ishga tushiring."))
            return

        if opts['check']:
            for f in files:
                role, mapping, header, _, meta = loader.iter_file(f, data_dir)
                self.stdout.write(self.style.MIGRATE_HEADING(f"\n{f.name}  →  {role}  {meta}"))
                for field, idx in mapping.items():
                    self.stdout.write(f"   {field:14s} ← «{header[idx]}»")
                missing = [k for k in loader.REQUIRED[role] if k not in mapping]
                if missing:
                    self.stdout.write(self.style.ERROR(f"   TOPILMADI: {missing}  (data/sources.json orqali ko'rsating)"))
            return

        with transaction.atomic():
            for M in MODELS.values():
                M.objects.all().delete()
            ImportLog.objects.all().delete()
            seen = set()      # oldingi fayllarda uchragan shartnomalar (fayllararo takror)
            for f in files:
                cur = set()
                skipped = {'bo_sh': 0, 'takror': 0}
                role, mapping, header, gen, meta = loader.iter_file(f, data_dir)
                build = loader.BUILDERS[role]
                batch, n = [], 0
                for _, g, mult in gen:
                    obj = build(g, multiplier=mult, source=f.name)
                    if not obj:
                        skipped['bo_sh'] += 1
                        continue
                    if role == 'contracts':
                        key = (obj['buyer_stir'] or obj['buyer'], obj['supplier_stir'] or obj['supplier'],
                               obj['contract_no'], obj['date'], obj['amount'])
                        if key in seen:
                            skipped['takror'] += 1
                            continue
                        cur.add(key)
                    batch.append(MODELS[role](**obj))
                    n += 1
                    if len(batch) >= 5000:
                        MODELS[role].objects.bulk_create(batch)
                        batch = []
                if batch:
                    MODELS[role].objects.bulk_create(batch)
                seen |= cur
                missing = [k for k in loader.REQUIRED[role] if k not in mapping]
                note = f"Topilmagan ustunlar: {missing}. " if missing else ''
                note += f"O'tkazib yuborilgan: {skipped['bo_sh']} (supplier/summa yo'q), takror: {skipped['takror']}"
                ImportLog.objects.create(
                    filename=f.name, role=role, rows=n, note=note,
                    columns={k: header[i] for k, i in mapping.items()} | {'_meta': meta})
                style = self.style.WARNING if (missing or n == 0) else self.style.SUCCESS
                self.stdout.write(style(f"{f.name:34s} {role:10s} {n:>8} qator | {meta.get('rows', 0)} ta o'qildi | {note}"))

        if not opts['no_signals']:
            stats = signals.run_all()
            self.stdout.write(self.style.SUCCESS(f"Signallar: {stats['signals']}  {stats['by_kind']}"))
