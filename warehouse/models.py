import math

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q


class Refrigerator(models.Model):
    """1. Таблица холодильников (камер хранения)."""

    name = models.CharField(max_length=100, verbose_name="Название/номер камеры")
    device_token = models.CharField(max_length=64, unique=True, verbose_name="Токен контроллера")
    min_temp = models.FloatField(verbose_name="Мин. допустимая температура (°C)")
    max_temp = models.FloatField(verbose_name="Макс. допустимая температура (°C)")
    is_active = models.BooleanField(default=True, verbose_name="Камера активна")

    # Записываем в лог только если температура изменилась сильнее этого порога
    temp_delta_threshold = models.FloatField(default=0.2,verbose_name="Мин. изменение температуры для записи (°C)")

    # Сколько секунд разрешено находиться вне нормы
    alert_delay_seconds = models.PositiveIntegerField(default=60,verbose_name="Задержка тревоги (сек)")

    # Обновляется при каждом сигнале с платы
    last_seen_at = models.DateTimeField(null=True,blank=True,verbose_name="Последний сигнал от датчика")

    current_temperature = models.FloatField(null=True,blank=True,verbose_name="Текущая температура (°C)")
    current_humidity = models.FloatField(null=True,blank=True,verbose_name="Текущая влажность (%)")
    is_door_closed = models.BooleanField(null=True,blank=True,verbose_name="Дверца закрыта")
    bad_since = models.DateTimeField(null=True,blank=True,verbose_name="Начало нарушения")

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(min_temp__lte=F("max_temp")),
                name="fridge_valid_temperature_range",
            ),
            models.CheckConstraint(
                condition=Q(temp_delta_threshold__gte=0),
                name="fridge_nonnegative_delta",
            ),
            models.CheckConstraint(
                condition=Q(current_humidity__isnull=True) |
                          Q(current_humidity__gte=0, current_humidity__lte=100),
                name="fridge_humidity_range",
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}
        for field in ("min_temp", "max_temp", "temp_delta_threshold"):
            value = getattr(self, field)
            if value is not None:
                try:
                    valid = math.isfinite(value)
                except (TypeError, ValueError):
                    valid = False
                if not valid:
                    errors[field] = "Значение должно быть конечным числом."
        if (self.min_temp is not None and self.max_temp is not None
                and "min_temp" not in errors and "max_temp" not in errors):
            if self.min_temp > self.max_temp:
                errors["max_temp"] = "Максимальная температура не может быть ниже минимальной."
        if (self.temp_delta_threshold is not None and "temp_delta_threshold" not in errors
                and self.temp_delta_threshold < 0):
            errors["temp_delta_threshold"] = "Порог должен быть неотрицательным."
        if self.current_humidity is not None:
            try:
                valid = 0 <= self.current_humidity <= 100
            except TypeError:
                valid = False
            if not valid:
                errors["current_humidity"] = "Влажность должна быть от 0 до 100 %."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.name} ({self.min_temp}..{self.max_temp}°C)"


class TemperatureLog(models.Model):
    """2. Таблица изменений температуры и состояния дверцы."""

    refrigerator = models.ForeignKey(
        Refrigerator,
        on_delete=models.CASCADE,
        related_name="logs",
        verbose_name="Холодильник"
    )
    temperature = models.FloatField(verbose_name="Температура (°C)")
    is_door_closed = models.BooleanField(default=True, verbose_name="Дверца закрыта")
    recorded_at = models.DateTimeField(auto_now_add=True, verbose_name="Время изменения")

    def __str__(self):
        door = "Закрыта" if self.is_door_closed else "Открыта"
        return f"{self.refrigerator.name}: {self.temperature}°C, дверь {door} ({self.recorded_at:%H:%M:%S})"


class Incident(models.Model):
    """3. Журнал подтверждённых нарушений (после истечения задержки тревоги)."""

    refrigerator = models.ForeignKey(
        Refrigerator,
        on_delete=models.CASCADE,
        related_name="incidents",
        verbose_name="Холодильник"
    )
    reason = models.CharField(max_length=255, verbose_name="Причина нарушения")
    temperature = models.FloatField(verbose_name="Температура при сбое (°C)")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Время фиксации")
    is_resolved = models.BooleanField(default=False, verbose_name="Проблема решена")
    recovered_at = models.DateTimeField(null=True,blank=True,verbose_name="Время восстановления")

    def __str__(self):
        if self.recovered_at is None:
            status = "АКТИВЕН"
        elif self.is_resolved:
            status = "Решён"
        else:
            status = "Восстановлен"

        return f"[{status}] {self.refrigerator.name} — {self.reason}"


class Medication(models.Model):
    name= models.CharField(max_length=150,verbose_name="Название препарата")
    batch_number=models.CharField(max_length=50, verbose_name="Номер партии")
    expiration_date=models.DateField(verbose_name="Срок годности")
    quantity = models.PositiveIntegerField(
        null=True, blank=True,
        verbose_name="Количество упаковок",
        help_text="Оставьте пустым, если количество неизвестно.",
    )
    refrigerator = models.ForeignKey(
        Refrigerator,
        on_delete=models.CASCADE,
        related_name="medications",
        verbose_name="Холодильник"
    )

    def __str__(self):
        return f"{self.name} (партия {self.batch_number})"