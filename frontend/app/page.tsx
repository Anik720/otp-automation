'use client';

import { useState, useCallback } from 'react';
import { useRouter } from 'next/navigation';
import { startAutomation, listTasks, TaskStatus } from '@/lib/api';
import PhoneValidator from '@/components/PhoneValidator';
import {
  Globe, ChevronRight, Clock, CheckCircle, XCircle,
  Zap, Shield, Phone, Activity, ExternalLink, Plus
} from 'lucide-react';

export default function HomePage() {
  const router = useRouter();

  // Form state
  const [url, setUrl]               = useState('');
  const [phone, setPhone]           = useState('');
  const [countryCode, setCountryCode] = useState('US');
  const [email, setEmail]           = useState('');
  const [password, setPassword]     = useState('');
  const [username, setUsername]     = useState('');
  const [loading, setLoading]       = useState(false);
  const [error, setError]           = useState('');

  // Recent tasks (lazy loaded)
  const [recentTasks, setRecentTasks] = useState<TaskStatus[]>([]);
  const [tasksLoaded, setTasksLoaded] = useState(false);

  const loadRecent = useCallback(async () => {
    if (tasksLoaded) return;
    try {
      const tasks = await listTasks();
      setRecentTasks(tasks);
      setTasksLoaded(true);
    } catch { /* server might not be running yet */ }
  }, [tasksLoaded]);

  // Launch automation
  const handleStart = async () => {
    if (!url.trim() || !phone.trim()) {
      setError('URL and Phone number are required.');
      return;
    }
    setError('');
    setLoading(true);
    try {
      const res = await startAutomation({ url, phone, country_code: countryCode, email, password, username });
      router.push(`/automation/${res.task_id}`);
    } catch (e: any) {
      setError(e?.response?.data ? JSON.stringify(e.response.data) : 'Failed to start — is Django running?');
    } finally {
      setLoading(false);
    }
  };

  const statusIcon = (s: string) => {
    if (s === 'success')  return <CheckCircle size={14} color="var(--success)" />;
    if (s === 'failed')   return <XCircle size={14} color="var(--danger)" />;
    if (s === 'running')  return <Activity size={14} color="var(--accent-light)" />;
    return <Clock size={14} color="var(--text-muted)" />;
  };

  return (
    <main style={{ minHeight: '100vh', padding: '40px 24px', maxWidth: 1100, margin: '0 auto' }}>

      {/* ── Hero ── */}
      <div style={{ textAlign: 'center', marginBottom: 56, paddingTop: 20 }}>
        <div style={{
          display: 'inline-flex', alignItems: 'center', gap: 8,
          background: 'rgba(99,102,241,0.12)', border: '1px solid rgba(99,102,241,0.3)',
          borderRadius: 999, padding: '6px 16px', marginBottom: 20,
          fontSize: 13, color: 'var(--accent-light)',
        }}>
          <Zap size={13} /> Intelligent Web Automation Platform
        </div>
        <h1 style={{ fontSize: 'clamp(32px, 5vw, 56px)', fontWeight: 800, lineHeight: 1.15, marginBottom: 16 }}>
          <span className="gradient-text">Auto-Register, Login</span>
          <br />& Trigger OTP on Any Website
        </h1>
        <p style={{ fontSize: 16, color: 'var(--text-muted)', maxWidth: 560, margin: '0 auto' }}>
          Powered by Playwright + AI. Handles CAPTCHA, smart form filling,
          phone validation, and real-time progress tracking.
        </p>
      </div>

      {/* ── Feature chips ── */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, justifyContent: 'center', marginBottom: 48 }}>
        {[
          { icon: <Shield size={14} />, label: 'CAPTCHA Bypass (reCAPTCHA v2/v3, hCaptcha, Turnstile)' },
          { icon: <Globe size={14} />,  label: 'Smart Form Detection (any website)' },
          { icon: <Phone size={14} />,  label: 'Carrier Validation' },
          { icon: <Activity size={14} />, label: 'Real-time Progress' },
        ].map(({ icon, label }) => (
          <div key={label} style={{
            display: 'flex', alignItems: 'center', gap: 7,
            background: 'rgba(255,255,255,0.04)', border: '1px solid var(--border)',
            borderRadius: 999, padding: '6px 14px', fontSize: 12.5, color: 'var(--text-muted)',
          }}>
            <span style={{ color: 'var(--accent-light)' }}>{icon}</span>
            {label}
          </div>
        ))}
      </div>

      {/* ── Main form card ── */}
      <div className="glass-strong fade-in" style={{ padding: 36, marginBottom: 40 }}>
        <h2 style={{ fontSize: 20, fontWeight: 700, marginBottom: 28, display: 'flex', alignItems: 'center', gap: 10 }}>
          <div style={{
            background: 'rgba(99,102,241,0.15)', borderRadius: 10, padding: 8,
            color: 'var(--accent-light)',
          }}>
            <Zap size={16} />
          </div>
          Start New Automation
        </h2>

        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 32 }}>
          {/* Left: URL + optional credentials */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
            {/* Target URL */}
            <div>
              <label style={{ fontSize: 13, color: 'var(--text-muted)', marginBottom: 6, display: 'flex', alignItems: 'center', gap: 5 }}>
                <Globe size={12} /> Target Website URL <span style={{ color: 'var(--danger)' }}>*</span>
              </label>
              <input
                id="target-url"
                type="url"
                className="input"
                placeholder="https://example.com"
                value={url}
                onChange={e => setUrl(e.target.value)}
              />
              <p style={{ fontSize: 11.5, color: 'var(--text-muted)', marginTop: 5 }}>
                Enter the homepage or registration page URL.
              </p>
            </div>

            {/* Optional credentials section */}
            <div>
              <div style={{
                fontSize: 12, color: 'var(--text-muted)', marginBottom: 12,
                display: 'flex', alignItems: 'center', gap: 8,
              }}>
                <div style={{ flex: 1, height: 1, background: 'var(--border)' }} />
                Optional Credentials (auto-generated if blank)
                <div style={{ flex: 1, height: 1, background: 'var(--border)' }} />
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                <input id="opt-email"    type="email"    className="input" placeholder="Email (optional)"    value={email}    onChange={e => setEmail(e.target.value)} />
                <input id="opt-password" type="password" className="input" placeholder="Password (optional)" value={password} onChange={e => setPassword(e.target.value)} />
                <input id="opt-username" type="text"     className="input" placeholder="Username (optional)" value={username} onChange={e => setUsername(e.target.value)} />
              </div>
            </div>
          </div>

          {/* Right: Phone validator */}
          <div>
            <div style={{ marginBottom: 6 }}>
              <span style={{ fontSize: 13, color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: 5 }}>
                <Phone size={12} /> Phone Number for OTP <span style={{ color: 'var(--danger)' }}>*</span>
              </span>
            </div>
            <PhoneValidator
              phone={phone}
              setPhone={setPhone}
              countryCode={countryCode}
              setCountryCode={setCountryCode}
            />
          </div>
        </div>

        {/* Error */}
        {error && (
          <div style={{
            marginTop: 20, background: 'rgba(239,68,68,0.1)', border: '1px solid rgba(239,68,68,0.3)',
            borderRadius: 10, padding: '12px 16px', fontSize: 13.5, color: '#ef4444',
          }}>
            {error}
          </div>
        )}

        {/* Submit button */}
        <div style={{ marginTop: 28, display: 'flex', justifyContent: 'flex-end' }}>
          <button
            id="start-automation-btn"
            className="btn-primary"
            onClick={handleStart}
            disabled={loading}
            style={{ fontSize: 15, padding: '13px 36px', display: 'flex', alignItems: 'center', gap: 10 }}
          >
            {loading ? (
              <><span className="spinner" /> Launching...</>
            ) : (
              <>Start Automation <ChevronRight size={18} /></>
            )}
          </button>
        </div>
      </div>

      {/* ── Recent tasks ── */}
      <div className="glass fade-in" style={{ padding: 28 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 20 }}>
          <h2 style={{ fontSize: 16, fontWeight: 700 }}>Recent Tasks</h2>
          <button
            id="refresh-tasks-btn"
            onClick={loadRecent}
            style={{
              background: 'rgba(99,102,241,0.12)', border: '1px solid rgba(99,102,241,0.3)',
              borderRadius: 8, padding: '6px 14px', color: 'var(--accent-light)',
              fontSize: 12.5, cursor: 'pointer',
            }}
          >
            Refresh
          </button>
        </div>

        {recentTasks.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '32px 0', color: 'var(--text-muted)' }}>
            <Plus size={28} style={{ margin: '0 auto 10px', display: 'block', opacity: 0.4 }} />
            No tasks yet — start your first automation above.
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {recentTasks.map(task => (
              <div
                key={task.id}
                onClick={() => router.push(`/automation/${task.id}`)}
                style={{
                  display: 'flex', alignItems: 'center', gap: 16,
                  background: 'rgba(255,255,255,0.03)', border: '1px solid var(--border)',
                  borderRadius: 10, padding: '12px 16px', cursor: 'pointer',
                  transition: 'border-color 0.2s, background 0.2s',
                }}
                className="task-row"
              >
                {statusIcon(task.status)}
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontSize: 13.5, fontWeight: 500, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {task.url}
                  </div>
                  <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 2 }}>
                    {task.phone} · {task.country_code} · {new Date(task.created_at).toLocaleString()}
                  </div>
                </div>
                <span className={`pill pill-${task.status}`}>{task.status}</span>
                <span style={{ fontSize: 13, color: 'var(--accent-light)' }}>{task.progress}%</span>
                <ExternalLink size={14} color="var(--text-muted)" />
              </div>
            ))}
          </div>
        )}
      </div>
    </main>
  );
}
