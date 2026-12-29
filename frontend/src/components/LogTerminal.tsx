import { Check, Copy, Download, Terminal } from 'lucide-react';
import { useState } from 'react';
import type { EventItem } from '../lib/schemas';
import { Button } from './Button';

interface LogTerminalProps {
  events: EventItem[];
  connectionState: 'connecting' | 'live' | 'reconnecting' | 'closed';
  jobFilename?: string;
}

const LEVEL_COLORS: Record<EventItem['level'], string> = {
  info: '#93c5fd',
  success: '#34d399',
  warning: '#fbbf24',
  error: '#f87171',
};

export function LogTerminal({
  events,
  connectionState,
  jobFilename = 'inspection',
}: LogTerminalProps) {
  const [copied, setCopied] = useState(false);

  const latestProgress = events.length > 0 ? events[events.length - 1]!.progress : 0;

  const formattedLines = events
    .map(
      (ev) =>
        `#${ev.seq} [${ev.time}] [${ev.level.toUpperCase()}] (${ev.step}) ${ev.message} (${ev.progress}%)`,
    )
    .join('\n');

  const handleCopy = async () => {
    if (!formattedLines) return;
    try {
      await navigator.clipboard.writeText(formattedLines);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard may be unavailable in headless contexts
    }
  };

  const handleDownload = () => {
    if (!formattedLines) return;
    const blob = new Blob([formattedLines + '\n'], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `${jobFilename.replace(/[^a-zA-Z0-9._-]/g, '_')}.log`;
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <section className="log-terminal" aria-label="Live processing log">
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 12,
          flexWrap: 'wrap',
          marginBottom: 10,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <Terminal size={16} aria-hidden="true" />
          <span style={{ fontWeight: 600 }}>Processing Log</span>
          <span
            style={{
              fontSize: 11,
              padding: '2px 8px',
              borderRadius: 999,
              background: '#172033',
              color: connectionState === 'live' ? '#34d399' : '#94a3b8',
            }}
          >
            {connectionState}
          </span>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ fontSize: 12, color: '#94a3b8' }}>{latestProgress}%</span>
          <Button
            onClick={handleCopy}
            disabled={events.length === 0}
            aria-label="Copy processing logs"
            style={{ height: 30, fontSize: 12, background: '#172033', color: '#e2e8f0', borderColor: '#263244' }}
          >
            {copied ? <Check size={13} aria-hidden="true" /> : <Copy size={13} aria-hidden="true" />}
            <span>{copied ? 'Copied' : 'Copy'}</span>
          </Button>
          <Button
            onClick={handleDownload}
            disabled={events.length === 0}
            aria-label="Download processing logs"
            style={{ height: 30, fontSize: 12, background: '#172033', color: '#e2e8f0', borderColor: '#263244' }}
          >
            <Download size={13} aria-hidden="true" />
            <span>Download</span>
          </Button>
        </div>
      </div>

      <div
        role="progressbar"
        aria-valuenow={latestProgress}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label="Inspection progress"
        style={{
          height: 6,
          background: '#1e293b',
          borderRadius: 999,
          overflow: 'hidden',
          marginBottom: 12,
        }}
      >
        <div
          style={{
            width: `${latestProgress}%`,
            height: '100%',
            background: '#4f46e5',
            transition: 'width 180ms ease',
          }}
        />
      </div>

      <div style={{ maxHeight: 220, overflowY: 'auto', display: 'grid', gap: 4 }}>
        {events.length === 0 ? (
          <div style={{ color: '#94a3b8' }}>Waiting for inspection events...</div>
        ) : (
          events.map((ev) => (
            <div key={ev.seq} style={{ display: 'flex', gap: 8, lineHeight: 1.45 }}>
              <span style={{ color: '#64748b', flexShrink: 0 }}>#{ev.seq}</span>
              <span style={{ color: LEVEL_COLORS[ev.level], flexShrink: 0 }}>
                [{ev.level.toUpperCase()}]
              </span>
              <span style={{ color: '#cbd5e1', flexShrink: 0 }}>{ev.step}:</span>
              <span style={{ wordBreak: 'break-word' }}>{ev.message}</span>
            </div>
          ))
        )}
      </div>
    </section>
  );
}
