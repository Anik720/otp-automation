"""
Django Channels WebSocket consumer for real-time automation updates.
Frontend connects to: ws://localhost:8000/ws/automation/<task_id>/
"""
import json
import logging
from channels.generic.websocket import AsyncWebsocketConsumer

logger = logging.getLogger('automation')


class AutomationConsumer(AsyncWebsocketConsumer):
    """WebSocket consumer — streams task progress to the frontend."""

    async def connect(self):
        self.task_id = self.scope['url_route']['kwargs']['task_id']
        self.group_name = f'automation_{self.task_id}'

        # Join task-specific channel group
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()
        logger.info("WS connected for task %s", self.task_id)

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.group_name, self.channel_name)
        logger.info("WS disconnected for task %s (code=%s)", self.task_id, close_code)

    # ── Receive from frontend (e.g., cancel command) ──────────────────────────
    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
            if data.get('action') == 'cancel':
                await self.channel_layer.group_send(
                    self.group_name,
                    {'type': 'task_cancelled', 'task_id': self.task_id},
                )
        except json.JSONDecodeError:
            pass

    # ── Handlers for messages coming from the Celery task ────────────────────

    async def task_progress(self, event):
        """Send progress update — screenshot is embedded for perfect browser sync."""
        await self.send(text_data=json.dumps({
            'type':        'progress',
            'task_id':     event['task_id'],
            'step':        event['step'],
            'progress':    event['progress'],
            'log':         event.get('log', ''),
            'current_url': event.get('current_url', ''),
            'screenshot':  event.get('screenshot', ''),   # base64 JPEG, may be empty
        }))

    async def task_completed(self, event):
        """Send completion notification to WebSocket client."""
        await self.send(text_data=json.dumps({
            'type': 'completed',
            'task_id': event['task_id'],
            'status': event['status'],
            'result': event.get('result', {}),
        }))

    async def task_failed(self, event):
        """Send failure notification to WebSocket client."""
        await self.send(text_data=json.dumps({
            'type': 'failed',
            'task_id': event['task_id'],
            'error': event.get('error', 'Unknown error'),
        }))

    async def task_cancelled(self, event):
        await self.send(text_data=json.dumps({
            'type': 'cancelled',
            'task_id': event['task_id'],
        }))

    async def task_screenshot(self, event):
        """Send live browser screenshot (base64 JPEG) to WebSocket client."""
        await self.send(text_data=json.dumps({
            'type': 'screenshot',
            'task_id': event['task_id'],
            'image_b64': event['image_b64'],
            'current_url': event.get('current_url', ''),
        }))
