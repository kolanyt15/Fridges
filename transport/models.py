
from django.db import models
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
            )
        ]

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

        indexes = [
            models.Index(
                fields=["trip", "-recorded_at"]
            )
        ]

    def __str__(self):
        return f"{self.trip.vehicle}: {self.recorded_at}"
