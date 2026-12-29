import { useQuery } from '@tanstack/react-query';
import { Bot, CheckCircle2, FileCheck2, Sparkles } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Button } from '../components/Button';
import { Card } from '../components/Card';
import { StatCard } from '../components/StatCard';
import { fetchHealth } from '../lib/api';

export function OverviewPage() {
  const healthQuery = useQuery({
    queryKey: ['health'],
    queryFn: fetchHealth,
  });

  const health = healthQuery.data;

  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">Overview</h1>
          <p className="page-description">
            Inspect images and videos for AI provenance markers and strip selected personal metadata safely.
          </p>
        </div>
        <Link to="/inspect">
          <Button variant="primary">Inspect media</Button>
        </Link>
      </div>

      <div className="stat-grid">
        <StatCard
          label="Files inspected"
          value={0}
          note="Backed by SQLite history (wired in Phase 5)"
          icon={<FileCheck2 size={16} aria-hidden="true" />}
        />
        <StatCard
          label="AI generated"
          value={0}
          note="C2PA, IPTC, or PNG parameters"
          icon={<Bot size={16} aria-hidden="true" />}
        />
        <StatCard
          label="AI edited"
          value={0}
          note="Composite or signed AI actions"
          icon={<Sparkles size={16} aria-hidden="true" />}
        />
        <StatCard
          label="No markers found"
          value={0}
          note="Absence of markers is not proof of human origin"
          icon={<CheckCircle2 size={16} aria-hidden="true" />}
        />
      </div>

      <div className="two-col-grid">
        <Card title="Engine Health" subtitle="Live local binary and library checks">
          {healthQuery.isLoading && <p>Checking C2PA, ExifTool, and ffprobe...</p>}
          {healthQuery.isError && (
            <p className="honest-notice">
              Unable to reach backend `/api/health`. Start the FastAPI server on port 8000.
            </p>
          )}
          {health && (
            <div style={{ display: 'grid', gap: 10 }}>
              <div>
                <strong>C2PA:</strong>{' '}
                <span className="mono">
                  {health.c2pa.available ? `v${health.c2pa.version ?? 'ready'}` : health.c2pa.detail}
                </span>
              </div>
              <div>
                <strong>ExifTool:</strong>{' '}
                <span className="mono">
                  {health.exiftool.available
                    ? `v${health.exiftool.version ?? 'ready'}`
                    : health.exiftool.detail}
                </span>
              </div>
              <div>
                <strong>ffprobe:</strong>{' '}
                <span className="mono">
                  {health.ffprobe.available ? health.ffprobe.version : health.ffprobe.detail}
                </span>
              </div>
              <div>
                <strong>Local retention:</strong>{' '}
                <span className="mono">{health.storage.retained_hours}h</span>
              </div>
            </div>
          )}
        </Card>

        <Card title="Provenance Policy" subtitle="Core guarantees">
          <div style={{ display: 'grid', gap: 10 }}>
            <div className="honest-notice">
              No AI markers found. This does not prove that the file is not AI-generated.
            </div>
            <p style={{ margin: 0, color: 'var(--muted)' }}>
              ProvenanceDesk never modifies original uploads and never strips C2PA, IPTC{' '}
              <code>DigitalSourceType</code>, AI XMP/EXIF/container tags, or visible/invisible watermarks.
            </p>
          </div>
        </Card>
      </div>
    </>
  );
}
