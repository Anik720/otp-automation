"""URL routing for automation app."""
from django.urls import path
from .views import StartAutomationView, TaskStatusView, TaskListView, CancelTaskView

urlpatterns = [
    path('start/', StartAutomationView.as_view(), name='automation-start'),
    path('status/<uuid:task_id>/', TaskStatusView.as_view(), name='automation-status'),
    path('list/', TaskListView.as_view(), name='automation-list'),
    path('cancel/<uuid:task_id>/', CancelTaskView.as_view(), name='automation-cancel'),
]
