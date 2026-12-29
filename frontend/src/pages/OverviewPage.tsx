import { useQuery } from '@tanstack/react-query';
import {
  Bot,
  Eraser,
  Eye,
  FileCheck2,
  Film,
  HardDrive,
  Image as ImageIcon,
  ShieldCheck,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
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
    queryFn: () => fetchHistory({ page: 1, page_size: 6 }),
  });

  const health = healthQuery.data;
  const stats = historyQuery.data?.stats;
  const recentJobs = historyQuery.data?.items ?? [];
  const fileTypes = historyQuery.data?.file_types ?? [];
  const dailyActivity = historyQuery.data?.daily_activity ?? [];

  const aiIndicatorCount =
    (stats?.ai_generated ?? 0) +
    (stats?.ai_edited ?? 0) +
    (stats?.likely_ai_generated ?? 0);

  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">MediaLens Overview</h1>
          <p className="page-description">
            Understand Your Media. Protect Your Privacy. Preserve Its Provenance.
          </p>
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <Link to="/image-analyzer">
            <Button variant="primary">Image Analyzer</Button>
          </Link>
          <Link to="/video-analyzer">
            <Button>Video Analyzer</Button>
          </Link>
        </div>
      </div>

      <div className="stat-grid">
        <StatCard
          label="Total files analyzed"
          value={stats?.total_inspected ?? 0}
          note={`${stats?.images_analyzed ?? 0} images · ${stats?.videos_analyzed ?? 0} videos`}
          icon={<FileCheck2 size={16} aria-hidden="true" />}
        />
        <StatCard
          label="Images / Videos"
          value={`${stats?.images_analyzed ?? 0} / ${stats?.videos_analyzed ?? 0}`}
          note="Analyzed locally in SQLite"
          icon={
            <span style={{ display: 'inline-flex', gap: 4 }}>
              <ImageIcon size={15} aria-hidden="true" />
              <Film size={15} aria-hidden="true" />
            </span>
          }
        />
        <StatCard
          label="AI indicators & watermarks"
          value={aiIndicatorCount}
          note={`${stats?.visible_watermarks ?? 0} visible watermark(s)`}
          icon={<Bot size={16} aria-hidden="true" />}
        />
        <StatCard
          label="C2PA & Cleanups"
          value={`${stats?.c2pa_credentials ?? 0} / ${stats?.cleanups_completed ?? 0}`}
          note="C2PA files · Verified privacy cleanups"
          icon={
            <span style={{ display: 'inline-flex', gap: 4 }}>
              <ShieldCheck size={15} aria-hidden="true" />
              <Eraser size={15} aria-hidden="true" />
            </span>
          }
        />
      </div>

      <div className="two-col-grid">
        <Card title="File Type Distribution" subtitle="Analyzed media formats from SQLite">
          {fileTypes.length === 0 ? (
            <p style={{ margin: 0, color: 'var(--muted)' }}>
              No media analyzed yet. Upload images or videos to populate format distribution.
            </p>
          ) : (
            <div style={{ width: '100%', height: 220 }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={fileTypes}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis dataKey="format" stroke="var(--muted)" fontSize={12} />
                  <YAxis allowDecimals={false} stroke="var(--muted)" fontSize={12} />
                  <Tooltip />
                  <Bar dataKey="count" fill="var(--accent)" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card title="Daily Processing Activity" subtitle="Inspections recorded per day">
          {dailyActivity.length === 0 ? (
            <p style={{ margin: 0, color: 'var(--muted)' }}>
              No daily processing records yet.
            </p>
          ) : (
            <div style={{ width: '100%', height: 220 }}>
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={dailyActivity}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis dataKey="date" stroke="var(--muted)" fontSize={12} />
                  <YAxis allowDecimals={false} stroke="var(--muted)" fontSize={12} />
                  <Tooltip />
                  <Area
                    type="monotone"
                    dataKey="count"
                    stroke="var(--accent)"
                    fill="var(--accent-soft)"
                    strokeWidth={2}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </div>

      <div className="two-col-grid">
        <Card
          title="Recent Activity"
          subtitle="Latest inspections, durations, and verdicts"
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
              No inspections yet. Start with Image Analyzer or Video Analyzer.
            </p>
          ) : (
            <ul style={{ listStyle: 'none', margin: 0, padding: 0, display: 'grid', gap: 10 }}>
              {recentJobs.map((job) => {
                const targetRoute = job.mime.startsWith('video/')
                  ? `/video-analyzer?jobId=${encodeURIComponent(job.id)}`
                  : `/image-analyzer?jobId=${encodeURIComponent(job.id)}`;
                return (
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
                        to={targetRoute}
                        style={{ fontWeight: 600, color: 'var(--accent)' }}
                      >
                        {job.filename}
                      </Link>
                      <div className="mono" style={{ fontSize: 11.5, color: 'var(--muted)' }}>
                        {job.operation} · {formatBytes(job.size)}
                        {job.duration_ms != null ? ` · ${job.duration_ms} ms` : ''}
                        {job.watermark_detected ? ' · watermark' : ''}
                      </div>
                    </div>
                    {job.verdict ? (
                      <VerdictBadge verdict={job.verdict} />
                    ) : (
                      <span className="badge badge-neutral">{job.status}</span>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </Card>

        <Card title="System Status" subtitle="Real local binary, engine, and storage health">
          {healthQuery.isLoading && <p>Checking MediaLens engines...</p>}
          {healthQuery.isError && (
            <p className="honest-notice">
              Unable to reach backend `/api/health`. Start the FastAPI server on port 8000.
            </p>
          )}
          {health && (
            <div style={{ display: 'grid', gap: 8, fontSize: 13 }}>
              <div>
                <strong>C2PA Engine:</strong>{' '}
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
                <strong>FFmpeg / ffprobe:</strong>{' '}
                <span className="mono">
                  {health.ffprobe.available && health.ffmpeg?.available
                    ? 'ready'
                    : health.ffprobe.detail ?? 'unavailable'}
                </span>
              </div>
              <div>
                <strong>Image Engine:</strong>{' '}
                <span className="mono">
                  {health.image_engine?.detail ?? '3-stage OpenCV NCC ready'}
                </span>
              </div>
              <div>
                <strong>Video Engine:</strong>{' '}
                <span className="mono">
                  {health.video_engine?.detail ?? '12-frame FFmpeg probe ready'}
                </span>
              </div>
              <div>
                <strong>Compute / GPU:</strong>{' '}
                <span className="mono">{health.gpu?.detail ?? 'CPU fallback active'}</span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <HardDrive size={14} aria-hidden="true" />
                <span>
                  Uploads: <span className="mono">{formatBytes(health.storage.uploads_bytes)}</span> ·
                  Outputs: <span className="mono">{formatBytes(health.storage.outputs_bytes)}</span> ·
                  Retention: <span className="mono">{health.storage.retained_hours}h</span>
                </span>
              </div>
            </div>
          )}
          <div className="honest-notice" style={{ marginTop: 12 }}>
            <Eye size={14} style={{ verticalAlign: 'middle', marginRight: 6 }} aria-hidden="true" />
            No AI markers found. This does not prove that the file is not AI-generated.
          </div>
        </Card>
      </div>
    </>
  );
}
