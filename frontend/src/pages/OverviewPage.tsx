import { useQuery } from '@tanstack/react-query';
import { Bot, CheckCircle2, FileCheck2, HardDrive, Sparkles } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Button } from '../components/Button';
import { Card } from '../components/Card';
import { StatCard } from '../components/StatCard';
import { VerdictBadge } from '../components/VerdictBadge';
import { fetchHealth, fetchHistory } from '../lib/api';

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function OverviewPage() {
  const healthQuery = useQuery({
    queryKey: ['health'],
    queryFn: fetchHealth,
  });

  const historyQuery = useQuery({
    queryKey: ['history', 'overview'],
    queryFn: () => fetchHistory({ page: 1, page_size: 5 }),
  });

  const health = healthQuery.data;
  const stats = historyQuery.data?.stats;
  const recentJobs = historyQuery.data?.items ?? [];
  const recentActivity = historyQuery.data?.recent_activity ?? [];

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
          value={stats?.total_inspected ?? 0}
          note="Persisted in local SQLite database"
          icon={<FileCheck2 size={16} aria-hidden="true" />}
        />
        <StatCard
          label="AI generated"
          value={stats?.ai_generated ?? 0}
          note="C2PA, IPTC, or PNG parameters"
          icon={<Bot size={16} aria-hidden="true" />}
        />
        <StatCard
          label="AI edited"
          value={stats?.ai_edited ?? 0}
          note="Composite or signed AI actions"
          icon={<Sparkles size={16} aria-hidden="true" />}
        />
        <StatCard
          label="No markers found"
          value={stats?.no_markers_found ?? 0}
          note="Not proof of human creation"
          icon={<CheckCircle2 size={16} aria-hidden="true" />}
        />
      </div>

      <div className="two-col-grid">
        <Card
          title="Recent Inspections"
          subtitle="Latest uploaded media jobs"
          actions={
            <Link to="/history">
              <Button>View all</Button>
            </Link>
          }
        >
          {historyQuery.isLoading ? (
            <p style={{ margin: 0, color: 'var(--muted)' }}>Loading recent jobs...</p>
          ) : recentJobs.length === 0 ? (
            <p style={{ margin: 0, color: 'var(--muted)' }}>
              No inspections yet. Upload an image or video on the Inspect page.
            </p>
          ) : (
            <ul style={{ listStyle: 'none', margin: 0, padding: 0, display: 'grid', gap: 10 }}>
              {recentJobs.map((job) => (
                <li
                  key={job.id}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 10,
                    paddingBottom: 8,
                    borderBottom: '1px solid var(--border)',
                    flexWrap: 'wrap',
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <Link
                      to={`/inspect?jobId=${encodeURIComponent(job.id)}`}
                      style={{ fontWeight: 600, color: 'var(--accent)' }}
                    >
                      {job.filename}
                    </Link>
                    <div className="mono" style={{ fontSize: 11.5, color: 'var(--muted)' }}>
                      {job.sha256.slice(0, 14)}… · {formatBytes(job.size)}
                    </div>
                  </div>
                  {job.verdict ? (
                    <VerdictBadge verdict={job.verdict} />
                  ) : (
                    <span className="badge badge-neutral">{job.status}</span>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="Latest Processing Activity" subtitle="Real backend pipeline events">
          {recentActivity.length === 0 ? (
            <p style={{ margin: 0, color: 'var(--muted)' }}>No processing events recorded yet.</p>
          ) : (
            <ul style={{ listStyle: 'none', margin: 0, padding: 0, display: 'grid', gap: 8 }}>
              {recentActivity.slice(0, 6).map((act, idx) => (
                <li key={`${act.job_id}-${idx}`} style={{ fontSize: 12.5 }}>
                  <span className="mono" style={{ fontWeight: 600 }}>
                    {act.filename}
                  </span>{' '}
                  <span style={{ color: 'var(--muted)' }}>({act.step}):</span> {act.message}
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <div className="two-col-grid">
        <Card title="Engine Health & Storage" subtitle="Live local binary checks">
          {healthQuery.isLoading && <p>Checking C2PA, ExifTool, and ffprobe...</p>}
          {healthQuery.isError && (
            <p className="honest-notice">
              Unable to reach backend `/api/health`. Start the FastAPI server on port 8000.
            </p>
          )}
          {health && (
            <div style={{ display: 'grid', gap: 8, fontSize: 13 }}>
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
              <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <HardDrive size={14} aria-hidden="true" />
                <span>
                  Uploads: <span className="mono">{formatBytes(health.storage.uploads_bytes)}</span> ·
                  Cleaned outputs:{' '}
                  <span className="mono">{formatBytes(health.storage.outputs_bytes)}</span> ·
                  Retention: <span className="mono">{health.storage.retained_hours}h</span>
                </span>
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
