"""Phone validation app config."""
from django.apps import AppConfig


class PhoneValidationConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'phone_validation'
    verbose_name = 'Phone Validation'
