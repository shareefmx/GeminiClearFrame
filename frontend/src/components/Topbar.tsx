import { ChevronRight, Shield } from 'lucide-react';
import type { HealthResponse } from '../lib/schemas';

interface TopbarProps {
  pageTitle: string;
  health?: HealthResponse;
  isLoading: boolean;
  isError: boolean;
}

export function Topbar({ pageTitle, health, isLoading, isError }: TopbarProps) {
  let dotClass = 'status-dot';
  let statusText = 'Checking engines...';

  if (isError) {
    dotClass = 'status-dot error';
    statusText = 'Backend unreachable';
  } else if (!isLoading && health) {
    if (health.status === 'ok') {
      dotClass = 'status-dot ok';
      statusText = 'All engines ready';
    } else {
      dotClass = 'status-dot degraded';
      statusText = 'Degraded engine status';
    }
  }

  return (
    <header className="topbar">
      <nav className="breadcrumb" aria-label="Breadcrumb">
        <span>MediaLens</span>
        <ChevronRight size={14} aria-hidden="true" />
        <span className="breadcrumb-current">{pageTitle}</span>
      </nav>

      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
        <div className="status-pill" title="Media stays on this machine">
          <Shield size={13} color="var(--success)" aria-hidden="true" />
          <span>Local Processing</span>
        </div>
        <div className="status-pill" role="status" aria-live="polite">
          <span className={dotClass} aria-hidden="true" />
          <span>{statusText}</span>
        </div>
      </div>
    </header>
  );
}
