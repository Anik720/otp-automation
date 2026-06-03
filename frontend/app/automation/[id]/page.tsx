'use client';

import { useCallback, useEffect, useState } from 'react';
import { useParams, useRouter } from 'next/navigation';
import { getTaskStatus, TaskStatus } from '@/lib/api';
import ProgressTracker from '@/components/ProgressTracker';
import LiveBrowser from '@/components/LiveBrowser';
import { ArrowLeft, Globe, Phone, Hash, Calendar, Flag } from 'lucide-react';

export default function AutomationDetailPage() {
  const { id }    = useParams<{ id: string }>();
  const router    = useRouter();
  const [task, setTask]       = useState<TaskStatus | null>(null);
  const [error, setError]     = useState('');
  const [loading, setLoading] = useState(true);

  // Live browser state — lifted here so LiveBrowser lives in right column
  const [screenshot, setScreenshot] = useState<string | null>(null);
  const [currentUrl, setCurrentUrl] = useState<string>('');

  const handleLiveUpdate = useCallback((img: string, url: string) => {
    if (img) setScreenshot(img);
    if (url) setCurrentUrl(url);
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const data = await getTaskStatus(id);
        setTask(data);
        setCurrentUrl(data.url ?? '');
      } catch {
        setError('Task not found or server unreachable.');
      } finally {
        setLoading(false);
      }
    })();
  }, [id]);

  if (loading) {
    return (
      <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: '100vh' }}>
        <div className="spinner" style={{ width: 40, height: 40, borderWidth: 3 }} />
      </div>
    );
  }

  if (error) {
    return (
      <main style={{ padding: '40px 24px', maxWidth: 700, margin: '0 auto' }}>
        <div style={{
          background: 'rgba(239,68,68,0.1)', border: '1px solid rgba(239,68,68,0.3)',
          borderRadius: 12, padding: '20px 24px', color: '#ef4444', fontSize: 15,
        }}>
          {error}
        </div>
      </main>
    );
  }

  if (!task) return null;

  const isActive = task.status === 'running' || task.status === 'pending';

  return (
    /* Full-viewport two-column layout */
    <div style={{
      display: 'flex',
      height: '100vh',
      overflow: 'hidden',
      background: 'var(--bg)',
    }}>

      {/* ── LEFT COLUMN — scrollable ─────────────────────────────────── */}
      <div style={{
        flex: 1,
        overflowY: 'auto',
        padding: '24px 20px 40px 24px',
        minWidth: 0,
      }}>

        {/* Back button */}
        <button
          onClick={() => router.push('/')}
          style={{
            display: 'inline-flex', alignItems: 'center', gap: 7,
            background: 'rgba(255,255,255,0.04)', border: '1px solid var(--border)',
            borderRadius: 9, padding: '7px 16px', color: 'var(--text-muted)',
            fontSize: 13, cursor: 'pointer', marginBottom: 20,
          }}
        >
          <ArrowLeft size={13} /> Back to Dashboard
        </button>

        {/* Task info card */}
        <div className="glass-strong" style={{ padding: '18px 22px', marginBottom: 16 }}>
          <div style={{
            display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 14,
          }}>
            <h1 style={{ fontSize: 18, fontWeight: 800, display: 'flex', alignItems: 'center', gap: 8 }}>
              <span style={{
                background: 'rgba(99,102,241,0.15)', borderRadius: 8, padding: '5px 7px',
                color: 'var(--accent-light)', display: 'flex',
              }}>
                <Globe size={15} />
              </span>
              Automation Task
            </h1>
            <span className={`pill pill-${task.status}`} style={{ fontSize: 11 }}>
              {task.status.toUpperCase()}
            </span>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {/* URL — full width */}
            <div style={{
              background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(255,255,255,0.06)',
              borderRadius: 8, padding: '9px 13px',
            }}>
              <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 4, display: 'flex', alignItems: 'center', gap: 4 }}>
                <Globe size={11} style={{ color: 'var(--accent-light)' }} /> Target URL
              </div>
              <div style={{ fontSize: 12.5, fontWeight: 600, fontFamily: 'monospace', color: '#a5b4fc', wordBreak: 'break-all' }}>
                {task.url}
              </div>
            </div>

            {/* Phone + Country + Task ID + Created */}
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
              {[
                { icon: <Phone size={11} />, label: 'Phone Number', value: task.phone, mono: false },
                { icon: <Flag size={11} />,  label: 'Country Code', value: task.country_code, mono: false },
                { icon: <Hash size={11} />,  label: 'Task ID',       value: task.id.slice(0, 20) + '…', mono: true },
                { icon: <Calendar size={11} />, label: 'Started',    value: new Date(task.created_at).toLocaleString(), mono: false },
              ].map(({ icon, label, value, mono }) => (
                <div key={label} style={{
                  background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(255,255,255,0.06)',
                  borderRadius: 8, padding: '9px 13px',
                }}>
                  <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 4, display: 'flex', alignItems: 'center', gap: 4 }}>
                    <span style={{ color: 'var(--accent-light)' }}>{icon}</span> {label}
                  </div>
                  <div style={{
                    fontSize: 13, fontWeight: 600,
                    fontFamily: mono ? 'monospace' : 'inherit',
                    color: mono ? '#a5b4fc' : 'inherit',
                  }}>
                    {value}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Progress tracker */}
        <div className="glass-strong" style={{ padding: '22px 24px' }}>
          <ProgressTracker
            taskId={task.id}
            initialStatus={task}
            onLiveUpdate={handleLiveUpdate}
          />
        </div>

      </div>

      {/* ── RIGHT COLUMN — sticky live browser ─────────────────────── */}
      <div style={{
        width: '48%',
        flexShrink: 0,
        height: '100vh',
        display: 'flex',
        flexDirection: 'column',
        padding: '24px 24px 24px 4px',
        borderLeft: '1px solid rgba(255,255,255,0.05)',
        background: 'rgba(255,255,255,0.01)',
      }}>
        <LiveBrowser
          screenshot={screenshot}
          currentUrl={currentUrl}
          isActive={isActive}
          fillHeight
        />
      </div>

    </div>
  );
}
