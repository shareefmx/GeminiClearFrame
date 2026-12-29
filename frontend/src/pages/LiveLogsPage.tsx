import { useQuery } from '@tanstack/react-query';
import { Copy, Download, Search, Trash2 } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { Button } from '../components/Button';
import { Card } from '../components/Card';
import { Modal } from '../components/Modal';
import { fetchLogs } from '../lib/api';
import type { LogEntry } from '../lib/schemas';
import { subscribeGlobalLogs } from '../lib/sse';

const LEVEL_COLORS: Record<LogEntry['level'], string> = {
  info: '#93c5fd',
  success: '#34d399',
  warning: '#fbbf24',
  error: '#f87171',
};

export function LiveLogsPage() {
  const [severity, setSeverity] = useState('');
  const [search, setSearch] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [streamed, setStreamed] = useState<LogEntry[]>([]);
  const [connState, setConnState] = useState<'connecting' | 'live' | 'reconnecting' | 'closed'>('closed');
  const [clearAfterId, setClearAfterId] = useState(0);
  const [confirmClearOpen, setConfirmClearOpen] = useState(false);

  const logsQuery = useQuery({
    queryKey: ['logs', { severity, search, dateFrom }],
    queryFn: () =>
      fetchLogs({
        severity: severity || undefined,
        search: search || undefined,
        date_from: dateFrom || undefined,
        limit: 200,
      }),
  });

  useEffect(() => {
    const maxLoadedId =
      logsQuery.data?.items.reduce((acc, item) => Math.max(acc, item.id), 0) ?? 0;
    const stop = subscribeGlobalLogs(maxLoadedId, {
      onConnectionChange: setConnState,
      onEntry: (entry) => {
        setStreamed((prev) =>
          prev.some((p) => p.id === entry.id) ? prev : [...prev, entry],
        );
      },
    });
    return () => stop();
  }, [logsQuery.data]);

  const combined = useMemo(() => {
    const base = logsQuery.data?.items ?? [];
    const byId = new Map<number, LogEntry>();
    for (const item of base) byId.set(item.id, item);
    for (const item of streamed) byId.set(item.id, item);

    return Array.from(byId.values())
      .filter((item) => item.id > clearAfterId)
      .filter((item) => (!severity ? true : item.level === severity))
      .filter((item) => {
        if (!search.trim()) return true;
        const q = search.toLowerCase();
        return (
          item.message.toLowerCase().includes(q) ||
          item.step.toLowerCase().includes(q) ||
          item.filename.toLowerCase().includes(q)
        );
      })
      .sort((a, b) => a.id - b.id);
  }, [logsQuery.data, streamed, clearAfterId, severity, search]);

  const formatted = combined
    .map(
      (ev) =>
        `[${new Date(ev.time).toLocaleTimeString()}] ${ev.level.toUpperCase().padEnd(7)} [${ev.filename}] (${ev.step}) ${ev.message}`,
    )
    .join('\n');

  const handleCopy = async () => {
    if (!formatted) return;
    try {
      await navigator.clipboard.writeText(formatted);
    } catch {
      // Clipboard may be unavailable
    }
  };

  const handleDownload = () => {
    if (!formatted) return;
    const blob = new Blob([formatted + '\n'], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'medialens_logs.log';
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">Live Logs</h1>
          <p className="page-description">
            Real-time backend execution events streamed over Server-Sent Events ({connState}).
          </p>
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <Button onClick={() => void handleCopy()} disabled={combined.length === 0}>
            <Copy size={14} aria-hidden="true" />
            <span>Copy logs</span>
          </Button>
          <Button onClick={handleDownload} disabled={combined.length === 0}>
            <Download size={14} aria-hidden="true" />
            <span>Download logs</span>
          </Button>
          <Button onClick={() => setConfirmClearOpen(true)} disabled={combined.length === 0}>
            <Trash2 size={14} aria-hidden="true" />
            <span>Clear UI view</span>
          </Button>
        </div>
      </div>

      <Card>
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginBottom: 14 }}>
          <div style={{ position: 'relative', flex: '1 1 220px' }}>
            <Search
              size={14}
              aria-hidden="true"
              style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)', color: 'var(--muted)' }}
            />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search file, step, or message..."
              aria-label="Search logs"
              style={{
                width: '100%',
                height: 38,
                padding: '0 10px 0 30px',
                borderRadius: 9,
                border: '1px solid var(--border)',
                background: 'var(--surface)',
                color: 'var(--text)',
                font: 'inherit',
              }}
            />
          </div>

          <select
            value={severity}
            onChange={(e) => setSeverity(e.target.value)}
            aria-label="Filter by severity"
            style={{
              height: 38,
              padding: '0 10px',
              borderRadius: 9,
              border: '1px solid var(--border)',
              background: 'var(--surface)',
              color: 'var(--text)',
              font: 'inherit',
            }}
          >
            <option value="">All severities</option>
            <option value="info">INFO</option>
            <option value="success">SUCCESS</option>
            <option value="warning">WARNING</option>
            <option value="error">ERROR</option>
          </select>

          <input
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            aria-label="Filter logs from date"
            style={{
              height: 38,
              padding: '0 10px',
              borderRadius: 9,
              border: '1px solid var(--border)',
              background: 'var(--surface)',
              color: 'var(--text)',
              font: 'inherit',
            }}
          />
        </div>

        <div className="log-terminal" style={{ maxHeight: 480, overflowY: 'auto', display: 'grid', gap: 5 }}>
          {combined.length === 0 ? (
            <div style={{ color: '#94a3b8' }}>No execution log entries match the current filters.</div>
          ) : (
            combined.map((ev) => (
              <div key={ev.id} style={{ display: 'flex', gap: 8, lineHeight: 1.45 }}>
                <span style={{ color: '#64748b', flexShrink: 0 }}>
                  [{new Date(ev.time).toLocaleTimeString()}]
                </span>
                <span style={{ color: LEVEL_COLORS[ev.level], flexShrink: 0 }}>
                  {ev.level.toUpperCase()}
                </span>
                <span style={{ color: '#cbd5e1', flexShrink: 0 }}>[{ev.filename}]</span>
                <span style={{ color: '#94a3b8', flexShrink: 0 }}>{ev.step}:</span>
                <span style={{ wordBreak: 'break-word' }}>{ev.message}</span>
              </div>
            ))
          )}
        </div>
      </Card>

      <Modal
        open={confirmClearOpen}
        title="Clear UI log view"
        onClose={() => setConfirmClearOpen(false)}
      >
        <p style={{ marginTop: 0 }}>
          Hide earlier events from the current UI log console? Backend database records remain intact.
        </p>
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
          <Button onClick={() => setConfirmClearOpen(false)}>Cancel</Button>
          <Button
            variant="primary"
            onClick={() => {
              const top = combined.reduce((m, e) => Math.max(m, e.id), clearAfterId);
              setClearAfterId(top);
              setConfirmClearOpen(false);
            }}
          >
            Confirm clear
          </Button>
        </div>
      </Modal>
    </>
  );
}
