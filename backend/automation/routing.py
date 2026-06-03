"""WebSocket URL routing for automation app."""
from django.urls import re_path
from .consumers import AutomationConsumer

websocket_urlpatterns = [
    re_path(r'^ws/automation/(?P<task_id>[0-9a-f-]+)/$', AutomationConsumer.as_asgi()),
]
