'use client';

import { useEffect, useRef, useState } from 'react';
import { Monitor, Globe, Wifi, WifiOff, Maximize2, Minimize2 } from 'lucide-react';

interface Props {
  screenshot: string | null;
  currentUrl: string;
  isActive: boolean;
  fillHeight?: boolean;
}

export default function LiveBrowser({ screenshot, currentUrl, isActive, fillHeight }: Props) {
  const [expanded, setExpanded] = useState(false);

  // Crossfade: two image slots, swap between them smoothly
  const [slotA, setSlotA] = useState<string | null>(null);
  const [slotB, setSlotB] = useState<string | null>(null);
  const [activeSlot, setActiveSlot] = useState<'A' | 'B'>('A');

  // Last-update freshness counter
  const [lastUpdated, setLastUpdated] = useState<number>(0); // seconds ago
  const lastUpdateTimeRef = useRef<number>(Date.now());
  const freshnessTimer = useRef<ReturnType<typeof setInterval> | null>(null);

  // When new screenshot arrives → load into inactive slot, then swap
  useEffect(() => {
    if (!screenshot) return;

    lastUpdateTimeRef.current = Date.now();
    setLastUpdated(0);

    if (activeSlot === 'A') {
      setSlotB(screenshot);
      // Small delay so browser decodes the new image before fading
      setTimeout(() => setActiveSlot('B'), 30);
    } else {
      setSlotA(screenshot);
      setTimeout(() => setActiveSlot('A'), 30);
    }
  }, [screenshot]);

  // Tick "last updated Xs ago" every second
  useEffect(() => {
    if (freshnessTimer.current) clearInterval(freshnessTimer.current);
    freshnessTimer.current = setInterval(() => {
      const secs = Math.floor((Date.now() - lastUpdateTimeRef.current) / 1000);
      setLastUpdated(secs);
    }, 1000);
    return () => {
      if (freshnessTimer.current) clearInterval(freshnessTimer.current);
    };
  }, []);

  const hasScreenshot = !!(slotA || slotB);
  const displayUrl    = currentUrl || 'Waiting for browser...';
  const shortUrl      = displayUrl.length > 72 ? displayUrl.slice(0, 72) + '…' : displayUrl;

  const freshnessColor =
    lastUpdated <= 1  ? '#22c55e' :
    lastUpdated <= 3  ? '#f59e0b' : '#ef4444';

  return (
    <div style={{
      display: 'flex', flexDirection: 'column', gap: 8,
      height: fillHeight ? '100%' : undefined,
    }}>

      {/* Header row */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexShrink: 0 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, fontWeight: 700 }}>
          <Monitor size={15} style={{ color: 'var(--accent-light)' }} />
          Live Browser Monitor
          {isActive ? (
            <span style={{
              display: 'inline-flex', alignItems: 'center', gap: 4,
              fontSize: 10, background: 'rgba(34,197,94,0.15)',
              border: '1px solid rgba(34,197,94,0.4)', borderRadius: 4,
              padding: '2px 8px', color: '#22c55e', fontWeight: 700,
            }}>
              <span style={{
                width: 5, height: 5, borderRadius: '50%', background: '#22c55e',
                display: 'inline-block', animation: 'livePulse 1.2s ease-in-out infinite',
              }} />
              LIVE
            </span>
          ) : (
            <span style={{
              fontSize: 10, background: 'rgba(255,255,255,0.06)',
              border: '1px solid var(--border)', borderRadius: 4,
              padding: '2px 8px', color: 'var(--text-muted)',
            }}>
              {hasScreenshot ? 'PAUSED' : 'WAITING'}
            </span>
          )}
        </div>

        {/* Freshness indicator + expand button */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          {hasScreenshot && (
            <span style={{
              fontSize: 10.5, color: freshnessColor,
              display: 'flex', alignItems: 'center', gap: 4,
              fontVariantNumeric: 'tabular-nums',
            }}>
              <span style={{ fontSize: 8, opacity: 0.7 }}>●</span>
              {lastUpdated === 0 ? 'just now' : `${lastUpdated}s ago`}
            </span>
          )}
          {!fillHeight && (
            <button
              onClick={() => setExpanded(p => !p)}
              style={{
                display: 'flex', alignItems: 'center', gap: 5,
                background: 'rgba(99,102,241,0.1)', border: '1px solid rgba(99,102,241,0.25)',
                borderRadius: 7, padding: '4px 10px', cursor: 'pointer',
                color: 'var(--accent-light)', fontSize: 12, fontWeight: 600,
              }}
            >
              {expanded ? <><Minimize2 size={11} /> Collapse</> : <><Maximize2 size={11} /> Expand</>}
            </button>
          )}
        </div>
      </div>

      {/* Browser window */}
      <div style={{
        borderRadius: 12, overflow: 'hidden',
        border: '1px solid rgba(99,102,241,0.2)',
        background: '#0d0d1a',
        boxShadow: '0 8px 32px rgba(0,0,0,0.5)',
        display: 'flex', flexDirection: 'column',
        flex: fillHeight ? 1 : undefined,
        transition: fillHeight ? 'none' : 'all 0.3s ease',
      }}>

        {/* Browser chrome / URL bar */}
        <div style={{
          background: '#111122',
          borderBottom: '1px solid rgba(255,255,255,0.07)',
          padding: '7px 12px',
          display: 'flex', alignItems: 'center', gap: 9,
          flexShrink: 0,
          userSelect: 'none',
        }}>
          {/* Traffic lights */}
          <div style={{ display: 'flex', gap: 5, flexShrink: 0 }}>
            <div style={{ width: 10, height: 10, borderRadius: '50%', background: '#ef4444', opacity: 0.8 }} />
            <div style={{ width: 10, height: 10, borderRadius: '50%', background: '#f59e0b', opacity: 0.8 }} />
            <div style={{ width: 10, height: 10, borderRadius: '50%', background: '#22c55e', opacity: 0.8 }} />
          </div>

          {/* URL bar */}
          <div style={{
            flex: 1, display: 'flex', alignItems: 'center', gap: 6,
            background: 'rgba(255,255,255,0.055)',
            border: '1px solid rgba(255,255,255,0.08)',
            borderRadius: 6, padding: '4px 10px', minWidth: 0,
          }}>
            {isActive
              ? <Wifi size={10} style={{ color: '#22c55e', flexShrink: 0 }} />
              : <WifiOff size={10} style={{ color: 'var(--text-muted)', flexShrink: 0 }} />}
            <Globe size={10} style={{ color: 'var(--accent-light)', flexShrink: 0 }} />
            <span style={{
              fontSize: 11, color: currentUrl ? '#c7d2fe' : 'var(--text-muted)',
              overflow: 'hidden', whiteSpace: 'nowrap', textOverflow: 'ellipsis',
              fontFamily: 'monospace', flex: 1,
            }}>
              {shortUrl}
            </span>
          </div>
        </div>

        {/* Screenshot viewport — crossfade container */}
        <div style={{
          position: 'relative',
          flex: 1,
          height: fillHeight ? undefined : expanded ? 570 : 390,
          background: '#080812',
          overflow: 'hidden',
        }}>

          {hasScreenshot ? (
            <>
              {/* Slot A */}
              {slotA && (
                <img
                  src={`data:image/jpeg;base64,${slotA}`}
                  alt=""
                  style={{
                    position: 'absolute', inset: 0,
                    width: '100%', height: '100%',
                    objectFit: 'contain',
                    opacity: activeSlot === 'A' ? 1 : 0,
                    transition: 'opacity 0.18s ease',
                    display: 'block',
                  }}
                />
              )}
              {/* Slot B */}
              {slotB && (
                <img
                  src={`data:image/jpeg;base64,${slotB}`}
                  alt=""
                  style={{
                    position: 'absolute', inset: 0,
                    width: '100%', height: '100%',
                    objectFit: 'contain',
                    opacity: activeSlot === 'B' ? 1 : 0,
                    transition: 'opacity 0.18s ease',
                    display: 'block',
                  }}
                />
              )}

              {/* Top scan-line when live */}
              {isActive && (
                <div style={{
                  position: 'absolute', left: 0, right: 0, height: 1, top: 0,
                  background: 'linear-gradient(90deg, transparent, rgba(99,102,241,0.6), transparent)',
                  animation: 'scanline 2s linear infinite',
                  pointerEvents: 'none',
                }} />
              )}
            </>
          ) : (
            /* No screenshot yet */
            <div style={{
              width: '100%', height: '100%',
              display: 'flex', flexDirection: 'column',
              alignItems: 'center', justifyContent: 'center',
              gap: 14, color: 'var(--text-muted)',
            }}>
              {isActive ? (
                <>
                  <div style={{
                    width: 44, height: 44, borderRadius: '50%',
                    border: '3px solid rgba(99,102,241,0.25)',
                    borderTop: '3px solid var(--accent-light)',
                    animation: 'spin 1s linear infinite',
                  }} />
                  <span style={{ fontSize: 13, color: 'var(--accent-light)' }}>
                    Launching browser...
                  </span>
                  <span style={{ fontSize: 11, opacity: 0.5 }}>
                    First screenshot incoming
                  </span>
                </>
              ) : (
                <>
                  <Monitor size={36} style={{ opacity: 0.18 }} />
                  <span style={{ fontSize: 13 }}>No screenshot available</span>
                </>
              )}
            </div>
          )}
        </div>

        {/* Status bar */}
        <div style={{
          background: '#0d0d1c',
          borderTop: '1px solid rgba(255,255,255,0.05)',
          padding: '4px 12px',
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          fontSize: 10, color: 'var(--text-muted)',
          flexShrink: 0,
        }}>
          <span style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
            <span style={{
              width: 6, height: 6, borderRadius: '50%',
              background: isActive ? '#22c55e' : '#555',
              display: 'inline-block',
              animation: isActive ? 'livePulse 1.2s ease-in-out infinite' : 'none',
            }} />
            {isActive ? 'Recording · ~0.8s interval' : 'Stopped'}
          </span>
          <span>1366 × 768 · JPEG</span>
        </div>
      </div>

      <style>{`
        @keyframes scanline {
          0%   { top: 0%; }
          100% { top: 100%; }
        }
        @keyframes spin {
          to { transform: rotate(360deg); }
        }
        @keyframes livePulse {
          0%, 100% { opacity: 1; }
          50%       { opacity: 0.35; }
        }
      `}</style>
    </div>
  );
}
