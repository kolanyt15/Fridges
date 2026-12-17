
from django.db import models
from django.db.models import F, Q
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.core.validators import MinValueValidator, MaxValueValidator


class Vehicle(models.Model):
    name = models.CharField(max_length=100)
    registration_number = models.CharField(
        max_length=20,
        unique=True
    )

    refrigerator = models.OneToOneField(
        "warehouse.Refrigerator",
        on_delete=models.PROTECT,
        related_name="transport_vehicle"
    )

    def __str__(self):
        return f"{self.name} ({self.registration_number})"


class Trip(models.Model):
    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.PROTECT,
        related_name="trips"
    )

    origin = models.CharField(max_length=200)
    destination = models.CharField(max_length=200)

    started_at = models.DateTimeField(
        default=timezone.now
    )

    finished_at = models.DateTimeField(
        null=True,
        blank=True
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["vehicle"],
                condition=models.Q(finished_at__isnull=True),
                name="one_active_trip_per_vehicle"
            ),
            models.CheckConstraint(
                condition=Q(finished_at__isnull=True) | Q(finished_at__gte=F("started_at")),
                name="trip_valid_dates",
            )
        ]

    def clean(self):
        super().clean()
        if self.started_at and self.finished_at and self.finished_at < self.started_at:
            raise ValidationError({"finished_at": "Рейс не может завершиться раньше начала."})

    def __str__(self):
        return f"{self.origin} — {self.destination}"


class GPSLog(models.Model):
    trip = models.ForeignKey(
        Trip,
        on_delete=models.CASCADE,
        related_name="gps_logs"
    )

    latitude = models.FloatField(
        validators=[
            MinValueValidator(-90),
            MaxValueValidator(90)
        ]
    )

    longitude = models.FloatField(
        validators=[
            MinValueValidator(-180),
            MaxValueValidator(180)
        ]
    )

    recorded_at = models.DateTimeField(
        default=timezone.now
    )

    class Meta:
        ordering = ["recorded_at", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(latitude__gte=-90, latitude__lte=90),
                name="gps_valid_latitude",
            ),
            models.CheckConstraint(
                condition=Q(longitude__gte=-180, longitude__lte=180),
                name="gps_valid_longitude",
            ),
        ]
        indexes = [
            models.Index(
                fields=["trip", "-recorded_at"]
            )
        ]

    def __str__(self):
        return f"{self.trip.vehicle}: {self.recorded_at}"



class Geofence(models.Model):
    """Круговая зона склада или пункта доставки в WGS 84."""

    name = models.CharField(max_length=150, verbose_name="Название зоны")
    latitude = models.FloatField(
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
        verbose_name="Широта",
    )
    longitude = models.FloatField(
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
        verbose_name="Долгота",
    )
    radius_m = models.PositiveIntegerField(
        default=150, validators=[MinValueValidator(1)],
        verbose_name="Радиус (м)",
    )
    is_active = models.BooleanField(default=True, verbose_name="Зона активна")

    class Meta:
        verbose_name = "Геозона"
        verbose_name_plural = "Геозоны"
        ordering = ["name", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(latitude__gte=-90, latitude__lte=90),
                name="geofence_valid_latitude",
            ),
            models.CheckConstraint(
                condition=Q(longitude__gte=-180, longitude__lte=180),
                name="geofence_valid_longitude",
            ),
            models.CheckConstraint(
                condition=Q(radius_m__gt=0),
                name="geofence_positive_radius",
            ),
        ]

    def __str__(self):
        return self.name


class GeofenceVisit(models.Model):
    """Наблюдаемый интервал нахождения транспорта внутри геозоны."""

    class EndReason(models.TextChoices):
        EXIT = "exit", "Выезд"
        GAP = "gap", "Потеря GPS-связи"
        TRIP_FINISHED = "trip_finished", "Рейс завершён без регистрации выезда"
        ZONE_DISABLED = "zone_disabled", "Зона отключена или изменена"

    trip = models.ForeignKey(Trip, on_delete=models.CASCADE, related_name="geofence_visits")
    geofence = models.ForeignKey(Geofence, on_delete=models.PROTECT, related_name="visits")
    # Снимок параметров необходим, чтобы старый рейс не зависел от редактирования зоны.
    zone_name = models.CharField(max_length=150)
    zone_latitude = models.FloatField()
    zone_longitude = models.FloatField()
    zone_radius_m = models.PositiveIntegerField()
    entered_at = models.DateTimeField()
    last_inside_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    end_reason = models.CharField(max_length=20, choices=EndReason.choices, blank=True)

    class Meta:
        ordering = ["entered_at", "id"]
        verbose_name = "Посещение геозоны"
        verbose_name_plural = "Посещения геозон"
        constraints = [
            models.UniqueConstraint(
                fields=["trip", "geofence"], condition=Q(ended_at__isnull=True),
                name="one_open_visit_per_trip_zone",
            ),
            models.CheckConstraint(
                condition=Q(last_inside_at__gte=F("entered_at")),
                name="visit_inside_after_entry",
            ),
            models.CheckConstraint(
                condition=Q(ended_at__isnull=True) | Q(ended_at__gte=F("last_inside_at")),
                name="visit_end_after_inside",
            ),
            models.CheckConstraint(
                condition=(
                    Q(ended_at__isnull=True, end_reason="") |
                    Q(ended_at__isnull=False, end_reason__in=[
                        "exit", "gap", "trip_finished", "zone_disabled"
                    ])
                ),
                name="visit_end_reason_consistent",
            ),
        ]

    def __str__(self):
        return f"{self.trip.vehicle} — {self.zone_name}"

    @property
    def duration_seconds(self):
        end = self.ended_at or self.last_inside_at
        return max(0, int((end - self.entered_at).total_seconds()))
