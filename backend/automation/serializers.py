"""DRF Serializers for automation app."""
from rest_framework import serializers
from .models import AutomationTask


class AutomationTaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = AutomationTask
        fields = [
            'id', 'url', 'phone', 'country_code',
            'status', 'current_step', 'progress',
            'logs', 'result', 'error',
            'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'status', 'current_step', 'progress',
            'logs', 'result', 'error', 'created_at', 'updated_at',
        ]


class StartAutomationSerializer(serializers.Serializer):
    url          = serializers.URLField()
    phone        = serializers.CharField(max_length=20)
    country_code = serializers.CharField(max_length=5, default='US')
    # Optional credentials — if not provided, the engine will generate random ones
    email        = serializers.EmailField(required=False, allow_blank=True)
    password     = serializers.CharField(required=False, allow_blank=True)
    username     = serializers.CharField(required=False, allow_blank=True)
