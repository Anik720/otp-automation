/**
 * API client — wraps all Django REST calls.
 * Base URL reads from NEXT_PUBLIC_API_URL env (default: http://localhost:8000)
 */
import axios from 'axios';

const BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

const api = axios.create({
  baseURL: BASE,
  headers: { 'Content-Type': 'application/json' },
});

// ── Types ─────────────────────────────────────────────────────────────────────

export interface StartPayload {
  url: string;
  phone: string;
  country_code: string;
  email?: string;
  password?: string;
  username?: string;
}

export interface StartResponse {
  task_id: string;
  status: string;
  ws_url: string;
}

export interface TaskStatus {
  id: string;
  url: string;
  phone: string;
  country_code: string;
  status: 'pending' | 'running' | 'success' | 'failed' | 'cancelled';
  current_step: string;
  progress: number;
  logs: string[];
  result: Record<string, unknown>;
  error: string;
  created_at: string;
  updated_at: string;
}

export interface PhoneValidation {
  valid: boolean;
  country: string;
  carrier: string;
  number_type: string;
  otp_supported: boolean;
  warnings: string[];
  formatted: string;
  e164: string;
}

// ── API calls ─────────────────────────────────────────────────────────────────

export async function startAutomation(payload: StartPayload): Promise<StartResponse> {
  const { data } = await api.post<StartResponse>('/api/automation/start/', payload);
  return data;
}

export async function getTaskStatus(taskId: string): Promise<TaskStatus> {
  const { data } = await api.get<TaskStatus>(`/api/automation/status/${taskId}/`);
  return data;
}

export async function listTasks(): Promise<TaskStatus[]> {
  const { data } = await api.get<TaskStatus[]>('/api/automation/list/');
  return data;
}

export async function cancelTask(taskId: string): Promise<{ status: string }> {
  const { data } = await api.post(`/api/automation/cancel/${taskId}/`);
  return data;
}

export async function validatePhone(phone: string, country_code: string): Promise<PhoneValidation> {
  const { data } = await api.post<PhoneValidation>('/api/phone/validate/', { phone, country_code });
  return data;
}

export default api;
