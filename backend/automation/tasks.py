"""Celery tasks for automation pipeline."""
import logging
import asyncio
from celery import shared_task
from asgiref.sync import async_to_sync, sync_to_async
from channels.layers import get_channel_layer

from .models import AutomationTask
from .engine.playwright_driver import WebAutomator

logger = logging.getLogger('automation')
channel_layer = get_channel_layer()


async def _push(task_id: str, event_type: str, **kwargs):
    """Send a message to the task's channel group (async)."""
    group = f'automation_{task_id}'
    await channel_layer.group_send(group, {'type': event_type, 'task_id': task_id, **kwargs})


async def _screenshot_push(task_id: str, image_b64: str, current_url: str = ''):
    """Push a live browser screenshot to frontend via WebSocket."""
    await _push(task_id, 'task_screenshot', image_b64=image_b64, current_url=current_url)


async def _progress(task_obj: AutomationTask, step: str, progress: int, log: str,
                    current_url: str = '', screenshot: str = ''):
    """Update model + push WS message with embedded screenshot for perfect sync."""
    @sync_to_async
    def _db_update():
        task_obj.current_step = step
        task_obj.progress = progress
        task_obj.save(update_fields=['current_step', 'progress', 'updated_at'])
        task_obj.add_log(log)

    await _db_update()
    await _push(
        str(task_obj.id),
        'task_progress',
        step=step,
        progress=progress,
        log=log,
        current_url=current_url,
        screenshot=screenshot,      # browser state at this exact moment
    )
    logger.info("[%s] %s — %s%%  %s", task_obj.id, step, progress, log)


@shared_task(bind=True, max_retries=0)
def run_automation_task(self, task_id: str, user_data: dict):
    """
    Main Celery task that drives the full automation pipeline:
    1. Validate phone
    2. Analyse website
    3. Launch browser (Playwright)
    4. Register / Login
    5. Find OTP page
    6. Trigger OTP
    """
    try:
        task = AutomationTask.objects.get(id=task_id)
    except AutomationTask.DoesNotExist:
        logger.error("Task %s not found", task_id)
        return

    task.status = AutomationTask.Status.RUNNING
    task.save(update_fields=['status'])

    automator = WebAutomator(task=task, progress_cb=_progress, screenshot_cb=_screenshot_push)

    try:
        # Run the async engine inside the sync Celery worker
        result = asyncio.run(automator.run(user_data))

        task.status = AutomationTask.Status.SUCCESS
        task.result = result
        task.progress = 100
        task.current_step = AutomationTask.Step.DONE
        task.save(update_fields=['status', 'result', 'progress', 'current_step'])

        async_to_sync(_push)(
            task_id,
            'task_completed',
            status='success',
            result=result,
        )
        logger.info("Task %s COMPLETED", task_id)

    except Exception as exc:
        logger.exception("Task %s FAILED: %s", task_id, exc)
        task.status = AutomationTask.Status.FAILED
        task.error = str(exc)
        task.save(update_fields=['status', 'error'])

        async_to_sync(_push)(task_id, 'task_failed', error=str(exc))
