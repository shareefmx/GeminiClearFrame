import {
  EventItemSchema,
  LogEntrySchema,
  type EventItem,
  type LogEntry,
} from './schemas';

export interface SseSubscriptionOptions {
  initialSeq?: number;
  onEvent: (event: EventItem) => void;
  onDone?: (status: string) => void;
  onConnectionChange?: (state: 'connecting' | 'live' | 'reconnecting' | 'closed') => void;
}

export function subscribeJobEvents(
  jobId: string,
  options: SseSubscriptionOptions,
): () => void {
  let lastSeq = options.initialSeq ?? 0;
  let closed = false;
  let source: EventSource | null = null;
  let retryTimer: number | null = null;
  let attempt = 0;

  const clearRetry = () => {
    if (retryTimer !== null) {
      window.clearTimeout(retryTimer);
      retryTimer = null;
    }
  };

  const connect = () => {
    if (closed) return;
    options.onConnectionChange?.(attempt === 0 ? 'connecting' : 'reconnecting');

    const url = `/api/jobs/${encodeURIComponent(jobId)}/events?since_seq=${lastSeq}`;
    source = new EventSource(url);

    source.onopen = () => {
      attempt = 0;
      options.onConnectionChange?.('live');
    };

    source.addEventListener('job_event', (msg) => {
      try {
        const parsed = EventItemSchema.safeParse(JSON.parse((msg as MessageEvent).data));
        if (parsed.success) {
          if (parsed.data.seq > lastSeq) {
            lastSeq = parsed.data.seq;
          }
          options.onEvent(parsed.data);
        }
      } catch {
        // Ignore malformed event line
      }
    });

    source.addEventListener('done', (msg) => {
      closed = true;
      source?.close();
      options.onConnectionChange?.('closed');
      try {
        const data = JSON.parse((msg as MessageEvent).data) as { status?: string };
        options.onDone?.(data.status ?? 'completed');
      } catch {
        options.onDone?.('completed');
      }
    });

    source.onerror = () => {
      source?.close();
      if (closed) return;
      attempt += 1;
      options.onConnectionChange?.('reconnecting');
      const delayMs = Math.min(4000, 400 * Math.pow(2, Math.min(attempt, 4)));
      clearRetry();
      retryTimer = window.setTimeout(connect, delayMs);
    };
  };

  connect();

  return () => {
    closed = true;
    clearRetry();
    source?.close();
    options.onConnectionChange?.('closed');
  };
}

export function subscribeGlobalLogs(
  initialId: number,
  options: {
    onEntry: (entry: LogEntry) => void;
    onConnectionChange?: (state: 'connecting' | 'live' | 'reconnecting' | 'closed') => void;
  },
): () => void {
  let cursor = initialId;
  let closed = false;
  let source: EventSource | null = null;
  let retryTimer: number | null = null;
  let attempt = 0;

  const connect = () => {
    if (closed) return;
    options.onConnectionChange?.(attempt === 0 ? 'connecting' : 'reconnecting');
    source = new EventSource(`/api/logs/stream?since_id=${cursor}`);

    source.onopen = () => {
      attempt = 0;
      options.onConnectionChange?.('live');
    };

    source.addEventListener('log_entry', (msg) => {
      try {
        const parsed = LogEntrySchema.safeParse(JSON.parse((msg as MessageEvent).data));
        if (parsed.success) {
          if (parsed.data.id > cursor) {
            cursor = parsed.data.id;
          }
          options.onEntry(parsed.data);
        }
      } catch {
        // Ignore malformed frame
      }
    });

    source.onerror = () => {
      source?.close();
      if (closed) return;
      attempt += 1;
      options.onConnectionChange?.('reconnecting');
      const delayMs = Math.min(4000, 500 * Math.pow(2, Math.min(attempt, 4)));
      if (retryTimer !== null) window.clearTimeout(retryTimer);
      retryTimer = window.setTimeout(connect, delayMs);
    };
  };

  connect();

  return () => {
    closed = true;
    if (retryTimer !== null) window.clearTimeout(retryTimer);
    source?.close();
    options.onConnectionChange?.('closed');
  };
}
