from warehouse.views import dashboard, medications_dashboard
from django.contrib import admin
from django.urls import path, include
from django.views.generic import RedirectView
from transport.views import transport_dashboard
from django.contrib.auth import views as auth_views

urlpatterns = [
    path('', RedirectView.as_view(pattern_name='dashboard', permanent=False)),
    path('medications/', medications_dashboard, name='medications-dashboard'),
    path('admin/', admin.site.urls),
    path("api/", include("warehouse.urls")),
    path("dashboard/", dashboard, name="dashboard"),
    path("api/transport/", include("transport.urls")),
    path("transport/", transport_dashboard, name="transport-dashboard"),
    path("login/",auth_views.LoginView.as_view(template_name="warehouse/login.html"),name="login"),
    path("logout/",auth_views.LogoutView.as_view(),name="logout"),
]
