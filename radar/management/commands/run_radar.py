from django.core.management.base import BaseCommand
from radar.services import signals


class Command(BaseCommand):
    help = "Bazadagi ma'lumotlar bo'yicha radar signallarini qayta hisoblaydi."

    def handle(self, *args, **opts):
        stats = signals.run_all()
        self.stdout.write(self.style.SUCCESS(f"Shartnomalar: {stats['contracts']}, signallar: {stats['signals']} {stats['by_kind']}"))
