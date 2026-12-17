"""Геозоны: пространственная проверка средствами PostGIS и учёт посещений."""

from django.db import connection
from django.db.models import F

from .models import Geofence, GeofenceVisit

GPS_GAP_SECONDS = 90


def containing_geofences(latitude, longitude):
    """ID активных круговых зон, содержащих GPS-точку (радиус в метрах).

    Координаты хранятся как обычные поля Django, чтобы приложение не требовало
    установки GDAL/GEOS на Windows. Географический расчёт выполняет PostgreSQL.
    """
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT id FROM transport_geofence
            WHERE is_active
              AND ST_DWithin(
                  ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)::geography,
                  ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
                  radius_m
              )
        """, [longitude, latitude])
        return {row[0] for row in cursor.fetchall()}


def close_visit(visit, ended_at, reason):
    visit.ended_at = ended_at
    visit.end_reason = reason
    visit.save(update_fields=["ended_at", "end_reason"])


def zone_snapshot_matches(visit, zone):
    return (
        visit.zone_name == zone.name and
        visit.zone_latitude == zone.latitude and
        visit.zone_longitude == zone.longitude and
        visit.zone_radius_m == zone.radius_m
    )


def register_geofence_observation(trip, gps):
    """Вызывается под блокировкой рейса в той же транзакции, что и GPSLog."""
    zones = {zone.id: zone for zone in Geofence.objects.filter(is_active=True)}
    inside_ids = containing_geofences(gps.latitude, gps.longitude) if zones else set()
    open_visits = {
        visit.geofence_id: visit
        for visit in trip.geofence_visits.select_for_update().filter(ended_at__isnull=True)
    }

    for zone_id, visit in open_visits.items():
        zone = zones.get(zone_id)
        if not zone or not zone_snapshot_matches(visit, zone):
            close_visit(visit, visit.last_inside_at, GeofenceVisit.EndReason.ZONE_DISABLED)
        elif (gps.recorded_at - visit.last_inside_at).total_seconds() >= GPS_GAP_SECONDS:
            # При потере связи точный момент выезда неизвестен.
            close_visit(visit, visit.last_inside_at, GeofenceVisit.EndReason.GAP)
        elif zone_id not in inside_ids:
            close_visit(visit, gps.recorded_at, GeofenceVisit.EndReason.EXIT)
        else:
            visit.last_inside_at = gps.recorded_at
            visit.save(update_fields=["last_inside_at"])
            inside_ids.discard(zone_id)

    for zone_id in inside_ids:
        zone = zones.get(zone_id)
        if zone:
            GeofenceVisit.objects.create(
                trip=trip, geofence=zone,
                zone_name=zone.name,
                zone_latitude=zone.latitude,
                zone_longitude=zone.longitude,
                zone_radius_m=zone.radius_m,
                entered_at=gps.recorded_at,
                last_inside_at=gps.recorded_at,
            )


def finish_trip_visits(trip):
    """Завершение рейса без фиктивной регистрации выезда."""
    trip.geofence_visits.filter(ended_at__isnull=True).update(
        ended_at=F("last_inside_at"),
        end_reason=GeofenceVisit.EndReason.TRIP_FINISHED,
    )
