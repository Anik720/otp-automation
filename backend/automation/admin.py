"""Automation app admin registration."""
from django.contrib import admin
from .models import AutomationTask


@admin.register(AutomationTask)
class AutomationTaskAdmin(admin.ModelAdmin):
    list_display  = ('id', 'url', 'phone', 'status', 'current_step', 'progress', 'created_at')
    list_filter   = ('status', 'current_step')
    search_fields = ('url', 'phone')
    readonly_fields = ('id', 'logs', 'result', 'celery_task_id', 'created_at', 'updated_at')
    ordering = ('-created_at',)
