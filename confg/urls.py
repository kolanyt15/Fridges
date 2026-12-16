from warehouse.views import dashboard
from django.contrib import admin
from django.urls import path,include
from transport.views import transport_dashboard

urlpatterns = [
    path('admin/', admin.site.urls),
    path("api/", include("warehouse.urls")),
    path("dashboard/", dashboard, name="dashboard"),
    path("api/transport/", include("transport.urls")),
    path("transport/", transport_dashboard, name="transport-dashboard"),
]
