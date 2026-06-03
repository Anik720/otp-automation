'use client';

import { useEffect, useRef, useState } from 'react';
import { TaskStatus, cancelTask } from '@/lib/api';
import { TaskWebSocket } from '@/lib/websocket';
import {
  CheckCircle, XCircle, Globe, Phone,
  Shield, Search, Zap, Radio, Trophy, X, MessageSquare
} from 'lucide-react';

interface Props {
  taskId: string;
  initialStatus: TaskStatus;
  onLiveUpdate?: (screenshot: string, url: string) => void;
}

const STEP_META: Record<string, { label: string; icon: React.ReactNode; color: string }> = {
  idle:             { label: 'Idle',              icon: <Radio size={14} />,   color: '#8888aa' },
  validating_phone: { label: 'Validating Phone',  icon: <Phone size={14} />,   color: '#f59e0b' },
  analyzing_site:   { label: 'Analysing Website', icon: <Globe size={14} />,   color: '#38bdf8' },
  launching_browser:{ label: 'Launching Browser', icon: <Zap size={14} />,     color: '#a78bfa' },
  registering:      { label: 'Registering',       icon: <Shield size={14} />,  color: '#818cf8' },
  logging_in:       { label: 'Logging In',        icon: <Shield size={14} />,  color: '#818cf8' },
  solving_captcha:  { label: 'Solving CAPTCHA',   icon: <Shield size={14} />,  color: '#f59e0b' },
  finding_otp:      { label: 'Finding OTP Page',  icon: <Search size={14} />,  color: '#38bdf8' },
  triggering_otp:   { label: 'Triggering OTP',    icon: <Phone size={14} />,   color: '#22c55e' },
  done:             { label: 'Complete',           icon: <Trophy size={14} />,  color: '#22c55e' },
};

const ORDERED_STEPS = [
  'launching_browser', 'analyzing_site', 'registering',
  'solving_captcha', 'finding_otp', 'triggering_otp', 'done',
];

export default function ProgressTracker({ taskId, initialStatus, onLiveUpdate }: Props) {
  const [status, setStatus] = useState<TaskStatus>(initialStatus);
  const [logs, setLogs]     = useState<string[]>(initialStatus.logs ?? []);
  const wsRef  = useRef<TaskWebSocket | null>(null);
  const logRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [logs]);

  useEffect(() => {
    if (['success', 'failed', 'cancelled'].includes(status.status)) return;

    const ws = new TaskWebSocket(taskId, {
      onProgress: (msg) => {
        setStatus(prev => ({ ...prev, current_step: msg.step, progress: msg.progress }));
        if (msg.log) setLogs(prev => [...prev, msg.log]);
        // screenshot is captured at the same instant as the log — perfect sync
        if (onLiveUpdate) onLiveUpdate(msg.screenshot ?? '', msg.current_url ?? '');
      },
      onCompleted: (msg) => {
        setStatus(prev => ({ ...prev, status: 'success', result: msg.result, progress: 100 }));
        setLogs(prev => [...prev, '🎉 Automation completed successfully!']);
      },
      onFailed: (msg) => {
        setStatus(prev => ({ ...prev, status: 'failed', error: msg.error }));
        setLogs(prev => [...prev, `❌ Failed: ${msg.error}`]);
      },
      onCancelled: () => {
        setStatus(prev => ({ ...prev, status: 'cancelled' }));
        setLogs(prev => [...prev, '🚫 Task was cancelled.']);
      },
      onScreenshot: (msg) => {
        if (onLiveUpdate) onLiveUpdate(msg.image_b64, msg.current_url ?? '');
      },
    });
    ws.connect();
    wsRef.current = ws;
    return () => ws.disconnect();
  }, [taskId]);

  const handleCancel = async () => {
    wsRef.current?.sendCancel();
    await cancelTask(taskId);
  };

  const currentStepMeta = STEP_META[status.current_step] || STEP_META['idle'];
  const isActive = status.status === 'running' || status.status === 'pending';

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>

      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          {isActive && <div className="pulse-dot" />}
          <span style={{ fontWeight: 700, fontSize: 16 }}>
            {isActive
              ? 'Running Automation...'
              : 'Automation ' + (status.status === 'success' ? 'Complete' : 'Ended')}
          </span>
          <span className={`pill pill-${status.status}`}>{status.status.toUpperCase()}</span>
        </div>
        {isActive && (
          <button id="cancel-task-btn" className="btn-danger" onClick={handleCancel}>
            <X size={14} style={{ marginRight: 4 }} />Cancel
          </button>
        )}
      </div>

      {/* Progress bar */}
      <div>
        <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 8 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13 }}>
            <span style={{ color: currentStepMeta.color }}>{currentStepMeta.icon}</span>
            <span style={{ color: currentStepMeta.color, fontWeight: 600 }}>{currentStepMeta.label}</span>
          </div>
          <span style={{ fontSize: 13, color: 'var(--text-muted)', fontWeight: 600 }}>{status.progress}%</span>
        </div>
        <div className="progress-track">
          <div className="progress-fill" style={{ width: `${status.progress}%` }} />
        </div>
      </div>

      {/* Step pipeline */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 4, overflowX: 'auto', paddingBottom: 4 }}>
        {ORDERED_STEPS.map((step, idx) => {
          const meta      = STEP_META[step];
          const stepIdx   = ORDERED_STEPS.indexOf(status.current_step);
          const isDone    = idx < stepIdx || status.status === 'success';
          const isCurrent = step === status.current_step;

          return (
            <div key={step} style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
              <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 4, minWidth: 76 }}>
                <div style={{
                  width: 32, height: 32, borderRadius: '50%',
                  border: `2px solid ${isDone ? '#22c55e' : isCurrent ? meta.color : 'rgba(255,255,255,0.1)'}`,
                  background: isDone ? 'rgba(34,197,94,0.1)' : isCurrent ? `${meta.color}22` : 'transparent',
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  color: isDone ? '#22c55e' : isCurrent ? meta.color : 'var(--text-muted)',
                  transition: 'all 0.3s ease',
                  animation: isCurrent && isActive ? 'pulse 2s infinite' : 'none',
                }}>
                  {isDone ? <CheckCircle size={13} /> : meta.icon}
                </div>
                <span style={{
                  fontSize: 9.5, textAlign: 'center',
                  color: isCurrent ? meta.color : 'var(--text-muted)',
                  fontWeight: isCurrent ? 600 : 400, whiteSpace: 'nowrap',
                }}>
                  {meta.label}
                </span>
              </div>
              {idx < ORDERED_STEPS.length - 1 && (
                <div style={{
                  height: 2, width: 16, flexShrink: 0, marginBottom: 20,
                  background: isDone ? 'rgba(34,197,94,0.5)' : 'rgba(255,255,255,0.08)',
                  transition: 'background 0.3s ease',
                }} />
              )}
            </div>
          );
        })}
      </div>

      {/* Live log terminal */}
      <div>
        <div style={{
          fontSize: 12, color: 'var(--text-muted)', marginBottom: 8,
          display: 'flex', alignItems: 'center', gap: 6,
        }}>
          <div style={{ width: 7, height: 7, borderRadius: '50%', background: '#22c55e' }} />
          Live Logs
        </div>
        <div id="log-terminal" className="log-terminal" ref={logRef} style={{ maxHeight: 220 }}>
          {logs.length === 0 && (
            <span style={{ color: 'var(--text-muted)' }}>Awaiting logs...</span>
          )}
          {logs.map((log, i) => (
            <div key={i} style={{ marginBottom: 3, lineHeight: 1.5 }}>
              <span style={{ color: '#6366f1', marginRight: 8 }}>›</span>
              {log}
            </div>
          ))}
          {isActive && <span style={{ animation: 'pulse 1s infinite', color: '#818cf8' }}>▌</span>}
        </div>
      </div>

      {/* OTP Proof Panel */}
      {status.status === 'success' && status.result && (() => {
        const r = status.result as Record<string, unknown>;
        const otpTriggered = Boolean(r.otp_triggered);
        const confirmed    = Boolean(r.otp_confirmed);
        const netConf      = Boolean(r.net_otp_confirmed);
        const phone        = String(r.phone_used ?? '');
        const phoneShown   = String(r.phone_shown_on_page ?? '');
        const msg          = String(r.confirmation_message ?? '');
        const confImg      = String(r.confirmation_screenshot ?? '');

        // 3-state logic: failed (red) | confirmed (green) | unverified (amber)
        const otpState = !otpTriggered ? 'failed'
                       : (confirmed || netConf) ? 'confirmed'
                       : 'unverified';

        const stateStyle = {
          failed:     { border: '1.5px solid rgba(239,68,68,0.5)',   bg: 'rgba(239,68,68,0.07)',   color: '#ef4444' },
          confirmed:  { border: '1.5px solid rgba(34,197,94,0.5)',   bg: 'rgba(34,197,94,0.07)',   color: '#22c55e' },
          unverified: { border: '1.5px solid rgba(245,158,11,0.4)',  bg: 'rgba(245,158,11,0.07)',  color: '#f59e0b' },
        }[otpState];

        const stateLabel = {
          failed:     'OTP NOT Sent',
          confirmed:  'OTP Sent — Confirmed',
          unverified: 'OTP Triggered (Unverified)',
        }[otpState];

        const stateDesc = {
          failed:     'Phone was rejected or button never clicked — OTP was NOT dispatched',
          confirmed:  'Page or network confirmed the SMS was dispatched',
          unverified: 'Button was clicked but no confirmation signal was detected',
        }[otpState];

        const StateIcon = () => otpState === 'confirmed'
          ? <CheckCircle size={20} color="#22c55e" />
          : otpState === 'failed'
          ? <XCircle size={20} color="#ef4444" />
          : <MessageSquare size={20} color="#f59e0b" />;

        return (
          <div className="fade-in" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>

            {/* OTP Sent Confirmation */}
            <div style={{
              borderRadius: 12, overflow: 'hidden',
              border: stateStyle.border,
              background: stateStyle.bg,
            }}>
              {/* Header */}
              <div style={{
                display: 'flex', alignItems: 'center', gap: 10,
                padding: '12px 16px',
                borderBottom: '1px solid rgba(255,255,255,0.06)',
              }}>
                <StateIcon />
                <div>
                  <div style={{ fontWeight: 800, fontSize: 15, color: stateStyle.color }}>
                    {stateLabel}
                  </div>
                  <div style={{ fontSize: 11.5, color: 'var(--text-muted)', marginTop: 2 }}>
                    {stateDesc}
                  </div>
                </div>
              </div>

              {/* Details */}
              <div style={{ padding: '12px 16px', display: 'flex', flexDirection: 'column', gap: 8 }}>

                {/* Phone used */}
                <div style={{
                  display: 'flex', alignItems: 'center', gap: 10,
                  background: 'rgba(255,255,255,0.04)', borderRadius: 8,
                  padding: '9px 14px',
                }}>
                  <Phone size={15} style={{ color: 'var(--accent-light)', flexShrink: 0 }} />
                  <div>
                    <div style={{ fontSize: 10.5, color: 'var(--text-muted)' }}>
                      {otpState === 'failed' ? 'Phone Attempted' : 'OTP Sent To'}
                    </div>
                    <div style={{ fontSize: 14, fontWeight: 700, fontFamily: 'monospace', color: '#a5b4fc' }}>
                      +{phone}
                    </div>
                  </div>
                  {phoneShown && (
                    <div style={{ marginLeft: 'auto', textAlign: 'right' }}>
                      <div style={{ fontSize: 10.5, color: 'var(--text-muted)' }}>Shown on page</div>
                      <div style={{ fontSize: 12, fontWeight: 600, color: '#22c55e', fontFamily: 'monospace' }}>
                        {phoneShown}
                      </div>
                    </div>
                  )}
                </div>

                {/* Confirmation message from page */}
                {msg && (
                  <div style={{
                    background: 'rgba(0,0,0,0.2)', borderRadius: 8,
                    padding: '9px 14px',
                    border: '1px solid rgba(255,255,255,0.06)',
                  }}>
                    <div style={{ fontSize: 10.5, color: 'var(--text-muted)', marginBottom: 4 }}>
                      Message detected on page
                    </div>
                    <div style={{ fontSize: 12.5, fontStyle: 'italic', color: '#c7d2fe', lineHeight: 1.5 }}>
                      "{msg}"
                    </div>
                  </div>
                )}

                {/* Network confirmation badge */}
                {netConf && (
                  <div style={{
                    display: 'flex', alignItems: 'center', gap: 8,
                    background: 'rgba(34,197,94,0.08)', borderRadius: 8,
                    padding: '8px 14px', border: '1px solid rgba(34,197,94,0.3)',
                  }}>
                    <CheckCircle size={13} color="#22c55e" />
                    <span style={{ fontSize: 12, color: '#86efac' }}>
                      Network confirmed — SMS endpoint returned success response
                    </span>
                  </div>
                )}

                {/* Confirmation screenshot */}
                {confImg && (
                  <div>
                    <div style={{ fontSize: 10.5, color: 'var(--text-muted)', marginBottom: 6 }}>
                      Page state at confirmation moment
                    </div>
                    <img
                      src={`data:image/jpeg;base64,${confImg}`}
                      alt="OTP confirmation screenshot"
                      style={{
                        width: '100%', borderRadius: 8,
                        border: '1px solid rgba(255,255,255,0.08)',
                        display: 'block',
                      }}
                    />
                  </div>
                )}
              </div>
            </div>

            {/* Other result fields */}
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
              {[
                { k: 'final_url',   label: 'Final URL' },
                { k: 'page_title',  label: 'Page Title' },
                { k: 'email_used',  label: 'Email Used' },
              ].map(({ k, label }) => r[k] ? (
                <div key={k} style={{
                  background: 'rgba(255,255,255,0.03)', borderRadius: 8, padding: '8px 12px',
                  border: '1px solid rgba(255,255,255,0.05)',
                }}>
                  <div style={{ fontSize: 10.5, color: 'var(--text-muted)', marginBottom: 2 }}>{label}</div>
                  <div style={{ fontSize: 12.5, fontWeight: 500, wordBreak: 'break-all' }}>
                    {String(r[k])}
                  </div>
                </div>
              ) : null)}
            </div>

          </div>
        );
      })()}

      {/* Error */}
      {status.status === 'failed' && status.error && (
        <div className="fade-in" style={{
          background: 'rgba(239,68,68,0.08)', border: '1px solid rgba(239,68,68,0.3)',
          borderRadius: 12, padding: '14px 16px',
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
            <XCircle size={16} color="var(--danger)" />
            <span style={{ fontWeight: 700, color: 'var(--danger)' }}>Automation Failed</span>
          </div>
          <div style={{ fontSize: 13, color: '#fca5a5', fontFamily: 'monospace' }}>{status.error}</div>
        </div>
      )}
    </div>
  );
}
