"""URL configuration for otp_automation project."""

from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/automation/', include('automation.urls')),
    path('api/phone/', include('phone_validation.urls')),
]
