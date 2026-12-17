from django.urls import path
from .views import GPSReceiver, VehicleList, TripTrajectory, TripList, GeofenceList

urlpatterns = [
    path("gps/", GPSReceiver.as_view(), name="gps"),
    path("vehicles/", VehicleList.as_view(), name="vehicles"),
    path("trips/<int:pk>/trajectory/", TripTrajectory.as_view(), name="trip-trajectory"),
    path("trips/", TripList.as_view(), name="trip-list"),
    path("geofences/", GeofenceList.as_view(), name="geofence-list"),
]
