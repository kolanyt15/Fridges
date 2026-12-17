from django.contrib import admin
from .models import Vehicle, Trip, GPSLog, Geofence, GeofenceVisit


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ("name", "registration_number", "refrigerator")
    search_fields = ("name", "registration_number")


@admin.register(Trip)
class TripAdmin(admin.ModelAdmin):
    list_display = ("vehicle", "origin", "destination", "started_at", "finished_at")
    list_filter = ("vehicle", "finished_at")
    search_fields = ("vehicle__name", "origin", "destination")
    date_hierarchy = "started_at"


@admin.register(GPSLog)
class GPSLogAdmin(admin.ModelAdmin):
    list_display = ("trip", "latitude", "longitude", "recorded_at")
    list_filter = ("trip",)
    date_hierarchy = "recorded_at"
    readonly_fields = ("trip", "latitude", "longitude", "recorded_at")

    def has_add_permission(self, request):
        return False


@admin.register(Geofence)
class GeofenceAdmin(admin.ModelAdmin):
    list_display = ("name", "latitude", "longitude", "radius_m", "is_active")
    search_fields = ("name",)
    list_filter = ("is_active",)


@admin.register(GeofenceVisit)
class GeofenceVisitAdmin(admin.ModelAdmin):
    list_display = ("trip", "zone_name", "entered_at", "last_inside_at",
                    "ended_at", "end_reason", "duration_seconds")
    list_filter = ("geofence", "end_reason")
    readonly_fields = (
        "trip", "geofence", "zone_name", "zone_latitude", "zone_longitude",
        "zone_radius_m", "entered_at", "last_inside_at", "ended_at", "end_reason",
    )
    date_hierarchy = "entered_at"

    def has_add_permission(self, request):
        return False
