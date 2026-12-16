from django.urls import path
from .views import TelemetryReceiver
from .views import TelemetryReceiver, RefrigeratorList
from .views import (TelemetryReceiver,RefrigeratorList,RefrigeratorHistory,IncidentList,)
urlpatterns = [
    path("telemetry/", TelemetryReceiver.as_view(),name="telemetry-receiver"),
    path("refrigerators/",RefrigeratorList.as_view(),name="refrigerator-list"),
    path("refrigerators/<int:pk>/history/",RefrigeratorHistory.as_view(),name="refrigerator-history"),
    path("incidents/",IncidentList.as_view(),name="incident-list"),
]