"""Проверка старых данных перед применением новых ограничений."""
import math

from django.core.management.base import BaseCommand, CommandError
from warehouse.models import Refrigerator
from transport.models import Trip, GPSLog


class Command(BaseCommand):
    help = "Проверить существующие данные перед миграцией ColdChain."

    def handle(self, *args, **options):
        problems = []
        for pk, lower, upper, delta, humidity in Refrigerator.objects.values_list(
            "pk", "min_temp", "max_temp", "temp_delta_threshold", "current_humidity"
        ).iterator():
            if (not all(math.isfinite(v) for v in (lower, upper, delta))
                    or lower > upper or delta < 0
                    or (humidity is not None and not 0 <= humidity <= 100)):
                problems.append(f"Refrigerator #{pk}: диапазон, порог или влажность")
        for pk, started, finished in Trip.objects.values_list(
            "pk", "started_at", "finished_at"
        ).iterator():
            if finished is not None and finished < started:
                problems.append(f"Trip #{pk}: дата завершения раньше начала")
        for pk, lat, lon in GPSLog.objects.values_list(
            "pk", "latitude", "longitude"
        ).iterator():
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                problems.append(f"GPSLog #{pk}: координаты вне допустимого диапазона")
        if problems:
            for problem in problems:
                self.stderr.write(problem)
            raise CommandError(
                "Обнаружены некорректные данные. Исправьте их в предыдущей версии "
                "проекта или в БД перед миграцией; записи не были изменены."
            )
        self.stdout.write(self.style.SUCCESS("Существующие данные прошли проверку."))
