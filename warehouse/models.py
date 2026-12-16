from django.db import models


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
        if self.is_resolved:
            status = "Решён"
        elif self.recovered_at is not None:
            status = "Восстановлен"
        else:
            status = "АКТИВЕН"

        return f"[{status}] {self.refrigerator.name} — {self.reason}"


class Medication(models.Model):
    name= models.CharField(max_length=150,verbose_name="Название препарата")
    batch_number=models.CharField(max_length=50, verbose_name="Номер партии")
    expiration_date=models.DateField(verbose_name="Срок годности")
    refrigerator = models.ForeignKey(
        Refrigerator,
        on_delete=models.CASCADE,
        related_name="medications",
        verbose_name="Холодильник"
    )

    def __str__(self):
        return f"{self.name} (партия {self.batch_number})"