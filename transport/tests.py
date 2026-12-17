from datetime import timedelta
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection, IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from warehouse.models import Refrigerator, Incident, Medication
from .geofences import containing_geofences, register_geofence_observation
from .models import Vehicle, Trip, GPSLog, Geofence, GeofenceVisit
from .views import get_trip_incidents, get_trip_geofence_visits


class TransportTests(TestCase):
    def setUp(self):
        self.fridge = Refrigerator.objects.create(
            name="Truck", device_token="test_truck", min_temp=2, max_temp=8)
        self.vehicle = Vehicle.objects.create(
            name="Truck", registration_number="TEST-1", refrigerator=self.fridge)
        self.now = timezone.now()
        self.trip = Trip.objects.create(
            vehicle=self.vehicle, origin="Склад", destination="Пункт доставки",
            started_at=self.now-timedelta(minutes=1))
        self.zone = Geofence.objects.create(name="Склад", latitude=53.9,
                                           longitude=27.55, radius_m=150)
        self.device = APIClient()
        self.user = get_user_model().objects.create_user("operator", password="test-pass-123")

    def observe(self, seconds, inside=True):
        gps = GPSLog.objects.create(
            trip=self.trip, latitude=53.9 if inside else 54,
            longitude=27.55, recorded_at=self.now+timedelta(seconds=seconds))
        with patch("transport.geofences.containing_geofences",
                   return_value={self.zone.id} if inside else set()):
            register_geofence_observation(self.trip, gps)
        return gps

    def send(self, **overrides):
        payload = dict(token=self.fridge.device_token, latitude=53.9, longitude=27.55)
        payload.update(overrides)
        with patch("transport.geofences.containing_geofences", return_value={self.zone.id}):
            return self.device.post(reverse("gps"), payload, format="json")

    def test_gps_packet_and_open_visit(self):
        self.assertEqual(self.send().status_code, 200)
        self.assertEqual(GPSLog.objects.count(), 1)
        visit = GeofenceVisit.objects.get()
        self.assertIsNone(visit.ended_at)
        self.assertEqual(visit.zone_name, "Склад")

    def test_invalid_gps_rejected(self):
        self.assertEqual(self.send(latitude=91).status_code, 400)
        self.assertEqual(self.send(longitude="NaN").status_code, 400)
        self.assertEqual(self.send(token="wrong").status_code, 404)
        self.assertFalse(GPSLog.objects.exists())

    def test_no_active_trip(self):
        self.trip.finished_at = self.now
        self.trip.save()
        self.assertEqual(self.send().status_code, 409)

    def test_transaction_rolls_back_if_spatial_query_fails(self):
        with patch("transport.geofences.containing_geofences", side_effect=RuntimeError("test")):
            with self.assertRaises(RuntimeError):
                self.device.post(reverse("gps"), {
                    "token": self.fridge.device_token, "latitude": 53.9, "longitude": 27.55,
                }, format="json")
        self.assertFalse(GPSLog.objects.exists())
        self.assertFalse(GeofenceVisit.objects.exists())

    def test_enter_exit_and_duration(self):
        self.observe(0, False)
        self.observe(10, True)
        self.observe(20, True)
        self.assertEqual(GeofenceVisit.objects.count(), 1)
        self.observe(30, False)
        visit = GeofenceVisit.objects.get()
        self.assertEqual(visit.end_reason, "exit")
        self.assertEqual(visit.duration_seconds, 20)
        self.assertEqual(get_trip_geofence_visits(self.trip)[0]["exited_at"], visit.ended_at)
        self.observe(45, True)
        self.assertEqual(GeofenceVisit.objects.count(), 2)

    def test_gap_is_not_recorded_as_exit(self):
        self.observe(0)
        self.observe(10)
        self.observe(110, True)
        visits = list(GeofenceVisit.objects.all())
        self.assertEqual(len(visits), 2)
        self.assertEqual(visits[0].end_reason, "gap")
        self.assertEqual(visits[0].duration_seconds, 10)
        self.assertIsNone(get_trip_geofence_visits(self.trip)[0]["exited_at"])
        self.assertIsNone(visits[1].ended_at)

    def test_disabled_zone_closes_visit_without_claiming_exit(self):
        self.observe(0)
        self.zone.is_active = False
        self.zone.save()
        self.observe(10, False)
        self.assertEqual(GeofenceVisit.objects.get().end_reason, "zone_disabled")

    def test_archived_zone_snapshot_and_trip_finish(self):
        self.observe(0)
        self.observe(10)
        self.trip.finished_at = self.now+timedelta(seconds=20)
        self.trip.save()
        self.zone.name = "Другое название"
        self.zone.save()
        visit = GeofenceVisit.objects.get()
        self.assertEqual(visit.end_reason, "trip_finished")
        self.assertEqual(visit.duration_seconds, 10)
        self.assertEqual(visit.zone_name, "Склад")
        self.assertIsNone(get_trip_geofence_visits(self.trip)[0]["exited_at"])

    def test_trip_constraints(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Trip.objects.create(vehicle=self.vehicle, origin="X", destination="Y")
        self.trip.finished_at = self.trip.started_at-timedelta(seconds=1)
        with self.assertRaises(ValidationError):
            self.trip.full_clean()

    def test_gps_coordinates_database_constraint(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            GPSLog.objects.create(trip=self.trip, latitude=99, longitude=27.55)

    def test_incident_last_known_position(self):
        gps = self.observe(0)
        incident = Incident.objects.create(refrigerator=self.fridge, reason="test", temperature=10)
        Incident.objects.filter(pk=incident.pk).update(created_at=gps.recorded_at+timedelta(seconds=5))
        data = get_trip_incidents(self.trip)
        self.assertEqual(data[0]["latitude"], gps.latitude)
        Incident.objects.filter(pk=incident.pk).update(created_at=gps.recorded_at+timedelta(seconds=91))
        self.assertIsNone(get_trip_incidents(self.trip)[0]["latitude"])

    def test_read_permissions_and_vehicle_status(self):
        self.assertIn(self.client.get(reverse("vehicles")).status_code, (401, 403))
        self.assertIn(self.client.get(reverse("geofence-list")).status_code, (401, 403))
        self.client.force_login(self.user)
        self.observe(0)
        response = self.client.get(reverse("vehicles"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["current_geofences"], ["Склад"])
        self.assertEqual(self.client.get(reverse("trip-list")).json()[0]["id"], self.trip.id)
        self.assertEqual(self.client.get(reverse("geofence-list")).json()[0]["name"], "Склад")
        page = self.client.get(reverse("transport-dashboard"))
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, 'id="gps-test-enabled"')
        self.assertNotContains(page, 'href="/admin/"')

    def test_transport_inventory_location(self):
        self.client.force_login(self.user)
        Medication.objects.create(name="Test", batch_number="B",
                                  expiration_date=timezone.localdate(),
                                  refrigerator=self.fridge, quantity=2)
        data = self.client.get(reverse("medication-list")).json()
        self.assertEqual(data[0]["location"], "transport")
        self.assertEqual(data[0]["vehicle_name"], self.vehicle.name)

    @skipUnless(connection.vendor == "postgresql", "Требуются PostgreSQL/PostGIS/MobilityDB")
    def test_real_postgis_and_mobilitydb(self):
        # Никаких подмен пространственных функций в этом тесте.
        self.assertIn(self.zone.id, containing_geofences(53.9, 27.55))
        self.assertNotIn(self.zone.id, containing_geofences(54.0, 27.55))
        for seconds, latitude in [(0, 53.9), (15, 54.0)]:
            gps = GPSLog.objects.create(trip=self.trip, latitude=latitude,
                                       longitude=27.55, recorded_at=self.now+timedelta(seconds=seconds))
            register_geofence_observation(self.trip, gps)
        self.client.force_login(self.user)
        result = self.client.get(reverse("trip-trajectory", args=[self.trip.id]))
        self.assertEqual(result.status_code, 200)
        data = result.json()
        self.assertEqual(data["point_count"], 2)
        self.assertEqual(data["geometry"]["type"], "LineString")
        self.assertGreater(data["distance_km"], 0)
        self.assertEqual(data["geofence_visits"][0]["status"], "exit")
