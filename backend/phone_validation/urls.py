"""Phone validation URL routing."""
from django.urls import path
from .views import ValidatePhoneView, CountryListView

urlpatterns = [
    path('validate/', ValidatePhoneView.as_view(), name='phone-validate'),
    path('countries/', CountryListView.as_view(), name='phone-countries'),
]
