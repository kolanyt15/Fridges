import json

from datetime import timedelta
from django.db import connection
from django.shortcuts import get_object_or_404
from django.db import transaction
from django.db.models import Exists, OuterRef, Subquery
from django.utils import timezone
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated

from warehouse.models import Incident
from warehouse.views import OFFLINE_TIMEOUT_SECONDS

from .models import Vehicle, Trip, GPSLog, Geofence, GeofenceVisit
from .geofences import register_geofence_observation, GPS_GAP_SECONDS
from .serializers import GPSInputSerializer


class GPSReceiver(APIView):
    permission_classes = [AllowAny]

    @transaction.atomic
    def post(self, request):
        serializer = GPSInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = serializer.validated_data

        vehicle = Vehicle.objects.filter(
            refrigerator__device_token=data["token"],
            refrigerator__is_active=True
        ).first()

        if vehicle is None:
            return Response(
                {"error": "Грузовик не найден"},
                status=404
            )

        trip = Trip.objects.select_for_update().filter(
            vehicle=vehicle,
            finished_at__isnull=True,
            started_at__lte=timezone.now(),
        ).first()

        if trip is None:
            return Response(
                {"error": "Нет активного рейса"},
                status=409
            )

        gps = GPSLog.objects.create(
            trip=trip,
            latitude=data["latitude"],
            longitude=data["longitude"]
        )
        register_geofence_observation(trip, gps)

        return Response({"status": "ok"})

def get_trip_incidents(trip):
    gps = GPSLog.objects.filter(
        trip=trip,
        recorded_at__lte=OuterRef("created_at"),
        recorded_at__gte=OuterRef("created_at") - timedelta(seconds=GPS_GAP_SECONDS)
    ).order_by("-recorded_at", "-id")

    incidents = Incident.objects.filter(
        refrigerator_id=trip.vehicle.refrigerator_id,
        created_at__gte=trip.started_at
    )

    if trip.finished_at is not None:
        incidents = incidents.filter(
            created_at__lte=trip.finished_at
        )

    incidents = incidents.annotate(
        latitude=Subquery(gps.values("latitude")[:1]),
        longitude=Subquery(gps.values("longitude")[:1])
    )

    return list(incidents.values(
        "id",
        "reason",
        "temperature",
        "created_at",
        "latitude",
        "longitude"
    ))

def get_trip_geofence_visits(trip):
    now = timezone.now()
    result = []
    for visit in trip.geofence_visits.all():
        status = visit.end_reason if visit.ended_at else (
            "gps_stale" if (now - visit.last_inside_at).total_seconds() >= GPS_GAP_SECONDS
            else "inside"
        )
        result.append({
            "id": visit.id,
            "geofence_id": visit.geofence_id,
            "name": visit.zone_name,
            "latitude": visit.zone_latitude,
            "longitude": visit.zone_longitude,
            "radius_m": visit.zone_radius_m,
            "entered_at": visit.entered_at,
            "last_inside_at": visit.last_inside_at,
            "ended_at": visit.ended_at,
            "exited_at": visit.ended_at if visit.end_reason == GeofenceVisit.EndReason.EXIT else None,
            "duration_seconds": visit.duration_seconds,
            "status": status,
        })
    return result


class GeofenceList(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(list(Geofence.objects.filter(is_active=True).values(
            "id", "name", "latitude", "longitude", "radius_m"
        )))


class TripTrajectory(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        trip = get_object_or_404(Trip, pk=pk)

        with connection.cursor() as cursor:
            cursor.execute("""
                WITH gps AS (
                    SELECT DISTINCT ON (recorded_at)
                        latitude,
                        longitude,
                        recorded_at
                    FROM transport_gpslog
                    WHERE trip_id = %s
                    ORDER BY recorded_at, id DESC
                ),
                temporal_route AS (
                    SELECT
                        COUNT(*) AS point_count,
                        CASE WHEN COUNT(*) > 0 THEN
                            tgeompointSeq(
                                array_agg(
                                    tgeompoint(
                                        ST_SetSRID(
                                            ST_MakePoint(
                                                longitude,
                                                latitude
                                            ),
                                            4326
                                        ),
                                        recorded_at
                                    )
                                    ORDER BY recorded_at
                                ),
                                'linear'
                            )
                        END AS route
                    FROM gps
                )
                SELECT
                    point_count,
                    ST_AsGeoJSON(trajectory(route)),
                    length(route::tgeogpoint)
                FROM temporal_route;
            """, [trip.id])

            point_count, geometry, distance = cursor.fetchone()

        return Response({
            "trip_id": trip.id,
            "point_count": point_count,
            "geometry": json.loads(geometry) if geometry else None,
            "distance_km": round(distance / 1000, 2) if distance else 0,
            "incidents": get_trip_incidents(trip),
            "geofence_visits": get_trip_geofence_visits(trip),
        })

class TripList(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        trips = Trip.objects.select_related(
            "vehicle"
        ).order_by("-started_at", "-id")

        result = [
            {
                "id": trip.id,
                "vehicle_id": trip.vehicle_id,
                "vehicle_name": trip.vehicle.name,
                "registration_number": trip.vehicle.registration_number,
                "origin": trip.origin,
                "destination": trip.destination,
                "started_at": trip.started_at,
                "finished_at": trip.finished_at,
                "is_finished": trip.finished_at is not None,
            }
            for trip in trips
        ]

        return Response(result)

class VehicleList(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):

        now = timezone.now()

        active_incidents = Incident.objects.filter(
            refrigerator_id=OuterRef("refrigerator_id"),
            recovered_at__isnull=True
        )

        vehicles = Vehicle.objects.select_related(
            "refrigerator"
        ).annotate(
            has_active_incident=Exists(active_incidents)
        ).order_by("id")

        result = []

        for vehicle in vehicles:

            fridge = vehicle.refrigerator

            trip = vehicle.trips.filter(
                finished_at__isnull=True,
                started_at__lte=now,
            ).first()

            gps = GPSLog.objects.filter(
                trip__vehicle=vehicle
            ).order_by("-recorded_at", "-id").first()

            if not fridge.is_active:
                fridge_status = "disabled"

            elif (
                fridge.last_seen_at is None
                or (now - fridge.last_seen_at).total_seconds()
                >= OFFLINE_TIMEOUT_SECONDS
            ):
                fridge_status = "offline"

            elif vehicle.has_active_incident:
                fridge_status = "alarm"

            elif fridge.bad_since is not None:
                fridge_status = "warning"

            else:
                fridge_status = "normal"

            gps_online = (
                gps is not None
                and trip is not None
                and gps.trip_id == trip.id
                and (now - gps.recorded_at).total_seconds()
                < OFFLINE_TIMEOUT_SECONDS
            )

            result.append({
                "id": vehicle.id,
                "name": vehicle.name,
                "registration_number": vehicle.registration_number,

                "temperature": fridge.current_temperature,
                "status": fridge_status,

                "latitude": gps.latitude if gps else None,
                "longitude": gps.longitude if gps else None,
                "gps_last_seen_at": gps.recorded_at if gps else None,
                "gps_online": gps_online,

                "trip_id": trip.id if trip else None,
                "origin": trip.origin if trip else None,
                "destination": trip.destination if trip else None,
                "current_geofences": list(
                    trip.geofence_visits.filter(
                        ended_at__isnull=True, geofence__is_active=True,
                        last_inside_at__gte=now - timedelta(seconds=GPS_GAP_SECONDS),
                    ).values_list("zone_name", flat=True)
                ) if trip and gps_online else [],
            })



        return Response(result)

@login_required
def transport_dashboard(request):
    response = render(request, "transport/dashboard.html")
    response["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response