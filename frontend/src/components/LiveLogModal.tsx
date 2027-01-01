import { useEffect, useRef, useState } from 'react';
import { Copy, Square, X } from 'lucide-react';
import type { JobEvent, JobStatus } from '../types';
import { api } from '../api';
import { formatStatusLabel } from '../utils/format';

interface LiveLogModalProps {
  jobId: string | null;
  onClose: () => void;
  onStatusDone?: () => void;
}

export function LiveLogModal({ jobId, onClose, onStatusDone }: LiveLogModalProps) {
  const [events, setEvents] = useState<JobEvent[]>([]);
  const [progress, setProgress] = useState(0);
  const [status, setStatus] = useState<JobStatus>('queued');
  const [copied, setCopied] = useState(false);
  const termRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!jobId) return;
    setEvents([]);
    setProgress(0);
    setStatus('queued');

    let active = true;
    let lastSeq = 0;
    const es = new EventSource(`/api/jobs/${encodeURIComponent(jobId)}/events?since_seq=0`);

    es.addEventListener('job_event', (evt) => {
      if (!active) return;
      const ev = JSON.parse((evt as MessageEvent).data) as JobEvent;
      if (ev.seq > lastSeq) {
        lastSeq = ev.seq;
        setEvents((prev) => [...prev, ev]);
        setProgress(ev.progress ?? 0);
      }
    });

    es.addEventListener('done', (evt) => {
      if (!active) return;
      const done = JSON.parse((evt as MessageEvent).data) as { status: JobStatus };
      setStatus(done.status);
      setProgress(100);
      es.close();
      onStatusDone?.();
    });

    es.onerror = () => {
      es.close();
    };

    return () => {
      active = false;
      es.close();
    };
  }, [jobId, onStatusDone]);

  useEffect(() => {
    if (termRef.current) {
      termRef.current.scrollTop = termRef.current.scrollHeight;
    }
  }, [events]);

  if (!jobId) return null;

  const isRunning = status === 'queued' || status === 'running';

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={onClose}>
      <div className="modal-card modal-lg" onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <img src="/logo.png" alt="GeminiClearFrame" style={{ width: 24, height: 24 }} />
            <div>
              <h3 className="modal-title">Live processing log · {jobId.slice(0, 8)}</h3>
              <div className="muted" style={{ fontSize: 12 }}>
                Status: {formatStatusLabel(status)} · {progress}%
              </div>
            </div>
          </div>
          <div className="btn-row">
            {isRunning && (
              <button
                type="button"
                className="btn btn-danger btn-sm"
                onClick={() => api.cancelJob(jobId)}
              >
                <Square size={13} />
                Cancel
              </button>
            )}
            <button
              type="button"
              className="btn btn-sm"
              onClick={async () => {
                const txt = events.map((e) => `[${e.level.toUpperCase()}] ${e.message}`).join('\n');
                if (navigator.clipboard) {
                  await navigator.clipboard.writeText(txt);
                  setCopied(true);
                  setTimeout(() => setCopied(false), 1800);
                }
              }}
            >
              <Copy size={13} />
              {copied ? 'Copied' : 'Copy'}
            </button>
            <button type="button" className="icon-btn" onClick={onClose} aria-label="Close">
              <X size={16} />
            </button>
          </div>
        </div>
        <div className="progress-track">
          <div
            className={`progress-fill ${
              status === 'completed'
                ? 'done'
                : status === 'failed'
                  ? 'failed'
                  : status === 'skipped' || status === 'cancelled'
                    ? 'skipped'
                    : ''
            }`}
            style={{ width: `${progress}%` }}
          />
        </div>
        <div className="log-terminal" ref={termRef}>
          {events.length === 0 ? (
            <div className="muted">Waiting for stream events...</div>
          ) : (
            events.map((ev) => (
              <div key={ev.seq} className={`log-line ${ev.level}`}>
                [{new Date(ev.created_at).toLocaleTimeString()}] [{ev.level}] {ev.message}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
