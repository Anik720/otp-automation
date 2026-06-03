/**
 * WebSocket client for real-time task progress.
 * Connects to Django Channels: ws://localhost:8000/ws/automation/<task_id>/
 */

const WS_BASE = process.env.NEXT_PUBLIC_WS_URL || 'ws://localhost:8000';

export type WsMessage =
  | { type: 'progress';   task_id: string; step: string; progress: number; log: string; current_url: string; screenshot: string }
  | { type: 'completed';  task_id: string; status: string; result: Record<string, unknown> }
  | { type: 'failed';     task_id: string; error: string }
  | { type: 'cancelled';  task_id: string }
  | { type: 'screenshot'; task_id: string; image_b64: string; current_url: string };

export interface WsCallbacks {
  onProgress?:   (msg: Extract<WsMessage, { type: 'progress' }>) => void;
  onCompleted?:  (msg: Extract<WsMessage, { type: 'completed' }>) => void;
  onFailed?:     (msg: Extract<WsMessage, { type: 'failed' }>) => void;
  onCancelled?:  (msg: Extract<WsMessage, { type: 'cancelled' }>) => void;
  onScreenshot?: (msg: Extract<WsMessage, { type: 'screenshot' }>) => void;
  onOpen?: () => void;
  onClose?: () => void;
}

export class TaskWebSocket {
  private ws: WebSocket | null = null;
  private taskId: string;
  private callbacks: WsCallbacks;

  constructor(taskId: string, callbacks: WsCallbacks) {
    this.taskId = taskId;
    this.callbacks = callbacks;
  }

  connect() {
    const url = `${WS_BASE}/ws/automation/${this.taskId}/`;
    this.ws = new WebSocket(url);

    this.ws.onopen = () => {
      console.log('WS connected:', url);
      this.callbacks.onOpen?.();
    };

    this.ws.onmessage = (event) => {
      try {
        const msg: WsMessage = JSON.parse(event.data);
        switch (msg.type) {
          case 'progress':   this.callbacks.onProgress?.(msg);   break;
          case 'completed':  this.callbacks.onCompleted?.(msg);  break;
          case 'failed':     this.callbacks.onFailed?.(msg);     break;
          case 'cancelled':  this.callbacks.onCancelled?.(msg);  break;
          case 'screenshot': this.callbacks.onScreenshot?.(msg); break;
        }
      } catch (e) {
        console.error('WS message parse error:', e);
      }
    };

    this.ws.onclose = () => {
      console.log('WS disconnected');
      this.callbacks.onClose?.();
    };

    this.ws.onerror = (e) => {
      console.error('WS error:', e);
    };
  }

  sendCancel() {
    this.ws?.send(JSON.stringify({ action: 'cancel' }));
  }

  disconnect() {
    this.ws?.close();
    this.ws = null;
  }
}
