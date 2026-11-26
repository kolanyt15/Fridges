from django.urls import path
from .views import TelemetryReceiver

urlpatterns = [
    path("telemetry/", TelemetryReceiver.as_view(),name="telemetry-receiver"),
]