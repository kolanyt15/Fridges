from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from transport.models import Vehicle
from .models import Refrigerator, TemperatureLog, Incident, Medication


class WarehouseTests(TestCase):
    def setUp(self):
        self.fridge = Refrigerator.objects.create(
            name="Склад 1", device_token="test_storage",
            min_temp=2, max_temp=8, alert_delay_seconds=60,
        )
        self.user = get_user_model().objects.create_user("operator", password="test-pass-123")
        self.device = APIClient()
        self.now = timezone.now()

    def send(self, temperature=5, door=True, at=None, **extra):
        payload = {
            "token": self.fridge.device_token,
            "temperature": temperature,
            "is_door_closed": door,
            **extra,
        }
        with patch("warehouse.views.timezone.now", return_value=at or self.now):
            return self.device.post(reverse("telemetry-receiver"), payload, format="json")

    def login(self):
        self.client.force_login(self.user)

    def test_deadband_and_current_state(self):
        self.assertEqual(self.send(5).status_code, 200)
        self.assertEqual(self.send(5.1, at=self.now+timedelta(seconds=5)).status_code, 200)
        self.assertEqual(TemperatureLog.objects.count(), 1)
        self.fridge.refresh_from_db()
        self.assertEqual(self.fridge.current_temperature, 5.1)
        self.assertEqual(self.fridge.last_seen_at, self.now+timedelta(seconds=5))
        self.send(5.2, at=self.now+timedelta(seconds=10))
        self.assertEqual(TemperatureLog.objects.count(), 2)

    def test_crossing_boundary_records_small_change(self):
        self.send(8)
        self.send(8.05, at=self.now+timedelta(seconds=5))
        self.assertEqual(TemperatureLog.objects.count(), 2)

    def test_door_change_records_log(self):
        self.send()
        self.send(door=False, at=self.now+timedelta(seconds=2))
        self.assertEqual(TemperatureLog.objects.count(), 2)

    def test_delayed_incident_no_duplicates_and_recovery(self):
        self.send(9)
        self.send(9, at=self.now+timedelta(seconds=59))
        self.assertFalse(Incident.objects.exists())
        self.send(9, at=self.now+timedelta(seconds=60))
        self.assertEqual(Incident.objects.count(), 1)
        self.send(10, at=self.now+timedelta(seconds=75))
        self.assertEqual(Incident.objects.count(), 1)
        self.send(5, at=self.now+timedelta(seconds=80))
        incident = Incident.objects.get()
        self.assertIsNotNone(incident.recovered_at)
        self.fridge.refresh_from_db()
        self.assertIsNone(self.fridge.bad_since)

    def test_short_violation_does_not_create_incident(self):
        self.send(9)
        self.send(5, at=self.now+timedelta(seconds=20))
        self.assertFalse(Incident.objects.exists())

    def test_gap_resets_pending_alarm(self):
        self.send(9)
        self.send(9, at=self.now+timedelta(seconds=95))
        self.assertFalse(Incident.objects.exists())
        self.fridge.refresh_from_db()
        self.assertEqual(self.fridge.bad_since, self.now+timedelta(seconds=95))
        self.send(9, at=self.now+timedelta(seconds=155))
        self.assertEqual(Incident.objects.count(), 1)

    def test_bad_packet_rejected(self):
        self.assertEqual(self.send("NaN").status_code, 400)
        self.assertEqual(self.send("Infinity").status_code, 400)
        self.assertEqual(self.send(humidity=101).status_code, 400)
        self.assertEqual(self.send(token="wrong").status_code, 404)
        self.assertFalse(TemperatureLog.objects.exists())

    def test_disabled_device_rejected(self):
        self.fridge.is_active = False
        self.fridge.save()
        self.assertEqual(self.send().status_code, 404)

    def test_range_validation_and_database_constraint(self):
        fridge = Refrigerator(name="X", device_token="x", min_temp=8, max_temp=2)
        with self.assertRaises(ValidationError):
            fridge.full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            fridge.save()

    def test_dashboard_permissions(self):
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)
        self.assertIn(self.client.get(reverse("refrigerator-list")).status_code, (401, 403))
        self.login()
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'href="/admin/"')
        self.assertEqual(self.client.get("/admin/").status_code, 302)
        self.assertEqual(self.client.post(reverse("logout")).status_code, 302)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)

    def test_operator_login(self):
        response = self.client.post(reverse("login"), {
            "username": "operator", "password": "test-pass-123",
        })
        self.assertRedirects(response, reverse("dashboard"))

    def test_store_transport_separation_and_offline(self):
        self.login()
        truck_fridge = Refrigerator.objects.create(
            name="Truck", device_token="truck", min_temp=2, max_temp=8)
        Vehicle.objects.create(name="Truck", registration_number="TEST",
                               refrigerator=truck_fridge)
        Incident.objects.create(refrigerator=truck_fridge,
                                reason="Test", temperature=10)
        data = self.client.get(reverse("refrigerator-list")).json()
        self.assertEqual([x["id"] for x in data], [self.fridge.id])
        self.assertEqual(data[0]["status"], "offline")
        self.assertEqual(self.client.get(reverse("incident-list")).json(), [])

    def test_operator_medication_inventory(self):
        self.login()
        today = timezone.localdate()
        Medication.objects.create(name="Тестовая партия", batch_number="T1",
                                  expiration_date=today-timedelta(days=1),
                                  refrigerator=self.fridge, quantity=5)
        Medication.objects.create(name="Тестовая партия 2", batch_number="T2",
                                  expiration_date=today+timedelta(days=15),
                                  refrigerator=self.fridge)
        response = self.client.get(reverse("medication-list"))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data[0]["expiration_status"], "expired")
        self.assertEqual(data[0]["quantity"], 5)
        self.assertEqual(data[1]["expiration_status"], "soon")
        self.assertIsNone(data[1]["quantity"])
        self.assertEqual(data[0]["location"], "warehouse")
        self.assertEqual(self.client.get(reverse("medications-dashboard")).status_code, 200)
        self.assertEqual(self.client.post(reverse("medication-list"), {}).status_code, 405)
