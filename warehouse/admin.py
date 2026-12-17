from django.contrib import admin
from .models import Refrigerator, TemperatureLog, Incident, Medication


@admin.register(Refrigerator)
class RefrigeratorAdmin(admin.ModelAdmin):
    list_display = ("name", "min_temp", "max_temp", "is_active", "last_seen_at")
    list_filter = ("is_active",)
    search_fields = ("name",)
    readonly_fields = ("last_seen_at", "current_temperature", "current_humidity",
                       "is_door_closed", "bad_since")


@admin.register(TemperatureLog)
class TemperatureLogAdmin(admin.ModelAdmin):
    list_display = ("refrigerator", "temperature", "is_door_closed", "recorded_at")
    list_filter = ("refrigerator", "is_door_closed")
    date_hierarchy = "recorded_at"
    readonly_fields = ("refrigerator", "temperature", "is_door_closed", "recorded_at")

    def has_add_permission(self, request):
        return False


@admin.register(Incident)
class IncidentAdmin(admin.ModelAdmin):
    list_display = ("refrigerator", "reason", "temperature", "created_at",
                    "recovered_at", "is_resolved")
    list_filter = ("refrigerator", "is_resolved")
    readonly_fields = ("refrigerator", "reason", "temperature", "created_at", "recovered_at")

    def has_add_permission(self, request):
        return False


@admin.register(Medication)
class MedicationAdmin(admin.ModelAdmin):
    list_display = ("name", "batch_number", "quantity", "expiration_date", "refrigerator")
    list_filter = ("refrigerator", "expiration_date")
    search_fields = ("name", "batch_number")
    date_hierarchy = "expiration_date"
