"""REST API views for automation app."""
import logging
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

from .models import AutomationTask
from .serializers import AutomationTaskSerializer, StartAutomationSerializer
from .tasks import run_automation_task

logger = logging.getLogger('automation')


class StartAutomationView(APIView):
    """POST /api/automation/start/ — kick off an automation job."""

    def post(self, request):
        serializer = StartAutomationSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data

        # Create task record
        task = AutomationTask.objects.create(
            url=data['url'],
            phone=data['phone'],
            country_code=data.get('country_code', 'US'),
        )

        # Build user_data dict for form filler
        user_data = {
            'phone': data['phone'],
            'email': data.get('email', ''),
            'password': data.get('password', ''),
            'username': data.get('username', ''),
        }

        # Dispatch to Celery
        celery_result = run_automation_task.delay(str(task.id), user_data)
        task.celery_task_id = celery_result.id
        task.save(update_fields=['celery_task_id'])

        logger.info("Automation task %s started for URL: %s", task.id, task.url)

        return Response(
            {
                'task_id': str(task.id),
                'status': task.status,
                'ws_url': f'/ws/automation/{task.id}/',
            },
            status=status.HTTP_201_CREATED,
        )


class TaskStatusView(APIView):
    """GET /api/automation/status/<task_id>/ — poll task status."""

    def get(self, request, task_id):
        try:
            task = AutomationTask.objects.get(id=task_id)
        except AutomationTask.DoesNotExist:
            return Response({'error': 'Task not found'}, status=status.HTTP_404_NOT_FOUND)

        serializer = AutomationTaskSerializer(task)
        return Response(serializer.data)


class TaskListView(APIView):
    """GET /api/automation/list/ — recent tasks."""

    def get(self, request):
        tasks = AutomationTask.objects.all()[:20]
        serializer = AutomationTaskSerializer(tasks, many=True)
        return Response(serializer.data)


class CancelTaskView(APIView):
    """POST /api/automation/cancel/<task_id>/ — cancel a running task."""

    def post(self, request, task_id):
        try:
            task = AutomationTask.objects.get(id=task_id)
        except AutomationTask.DoesNotExist:
            return Response({'error': 'Task not found'}, status=status.HTTP_404_NOT_FOUND)

        if task.status == AutomationTask.Status.RUNNING:
            task.status = AutomationTask.Status.CANCELLED
            task.save(update_fields=['status'])

        return Response({'status': task.status})
