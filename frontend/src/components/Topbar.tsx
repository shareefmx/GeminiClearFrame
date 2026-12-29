import { ChevronRight } from 'lucide-react';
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
        <span>ProvenanceDesk</span>
        <ChevronRight size={14} aria-hidden="true" />
        <span className="breadcrumb-current">{pageTitle}</span>
      </nav>

      <div className="status-pill" role="status" aria-live="polite">
        <span className={dotClass} aria-hidden="true" />
        <span>{statusText}</span>
      </div>
    </header>
  );
}
