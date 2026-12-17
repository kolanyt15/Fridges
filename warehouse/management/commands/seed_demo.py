from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from transport.geofences import register_geofence_observation
from transport.models import Vehicle, Trip, GPSLog, Geofence
from warehouse.models import Refrigerator, TemperatureLog, Medication


class Command(BaseCommand):
    help = "Создать демонстрационные данные ColdChain в пустой базе."

    @transaction.atomic
    def handle(self, *args, **options):
        # Не изменяем уже существующее оборудование и его историю.
        if (
            Refrigerator.objects.exists()
            or Vehicle.objects.exists()
            or Geofence.objects.exists()
        ):
            self.stdout.write(self.style.WARNING(
                "В базе уже есть данные. Ничего не изменено."
            ))
            return

        now = timezone.now()
        today = timezone.localdate()

        storage = Refrigerator.objects.create(
            name="Демо-склад 1",
            device_token="demo_storage_001",
            min_temp=2.0,
            max_temp=8.0,
            current_temperature=5.0,
            is_door_closed=True,
            last_seen_at=now,
        )

        Refrigerator.objects.create(
            name="Демо-склад 2",
            device_token="demo_storage_002",
            min_temp=-8.0,
            max_temp=-5.0,
        )

        truck_fridge = Refrigerator.objects.create(
            name="Демо-транспортная камера",
            device_token="demo_truck_001",
            min_temp=2.0,
            max_temp=8.0,
            current_temperature=5.0,
            is_door_closed=True,
            last_seen_at=now,
        )

        # Демонстрационная история; не показания реальных датчиков.
        for fridge in (storage, truck_fridge):
            for minutes, temperature in ((10, 4.5), (5, 5.3), (0, 5.0)):
                log = TemperatureLog.objects.create(
                    refrigerator=fridge,
                    temperature=temperature,
                    is_door_closed=True,
                )
                TemperatureLog.objects.filter(pk=log.pk).update(
                    recorded_at=now - timedelta(minutes=minutes)
                )

        vehicle = Vehicle.objects.create(
            name="Демо-грузовик",
            registration_number="DEMO-001",
            refrigerator=truck_fridge,
        )

        trip = Trip.objects.create(
            vehicle=vehicle,
            origin="Демо-склад",
            destination="Демо-пункт доставки",
            started_at=now - timedelta(minutes=5),
        )

        Geofence.objects.create(
            name="Демо-геозона",
            latitude=53.9006,
            longitude=27.5590,
            radius_m=200,
        )

        # Условные координаты для проверки карты и журнала посещений.
        # Используется тот же обработчик геозон, что и при реальном GPS-пакете.
        for seconds, latitude, longitude in (
            (40, 53.9006, 27.5590),
            (20, 53.9007, 27.5591),
            (3, 53.9040, 27.5590),
        ):
            gps = GPSLog.objects.create(
                trip=trip,
                latitude=latitude,
                longitude=longitude,
                recorded_at=now - timedelta(seconds=seconds),
            )
            register_geofence_observation(trip, gps)

        Medication.objects.create(
            name="Демо-препарат А",
            batch_number="DEMO-A001",
            quantity=50,
            expiration_date=today + timedelta(days=14),
            refrigerator=storage,
        )

        Medication.objects.create(
            name="Демо-препарат Б",
            batch_number="DEMO-B001",
            quantity=100,
            expiration_date=today - timedelta(days=2),
            refrigerator=truck_fridge,
        )

        self.stdout.write(self.style.SUCCESS(
            "Демонстрационные данные созданы."
        ))
        self.stdout.write("Токены тестовых устройств:")
        self.stdout.write("  demo_storage_001")
        self.stdout.write("  demo_storage_002")
        self.stdout.write("  demo_truck_001")
        self.stdout.write(
            "Создайте пользователя через createsuperuser, если его ещё нет."
        )
