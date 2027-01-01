import { useEffect, useState } from 'react';
import {
  Activity,
  CheckCircle2,
  Download,
  FileImage,
  FileVideo,
  HardDrive,
  Layers,
  RefreshCw,
  RotateCcw,
  Terminal,
  Trash2,
  XCircle,
} from 'lucide-react';
import type { DashboardStats, JobRecord, MediaType, PageId, StagedMedia } from '../types';
import { api, uploadWithProgress } from '../api';
import { Dropzone } from '../components/Dropzone';
import {
  formatBytes,
  formatDate,
  formatDimensions,
  formatDurationMs,
  formatModeLabel,
  formatStatusLabel,
  inferMediaTypeFromName,
} from '../utils/format';

interface DashboardPageProps {
  stats: DashboardStats | null;
  onNavigate: (page: PageId) => void;
  onOpenStaged: (staged: StagedMedia, targetPage: 'image-studio' | 'video-studio') => void;
  onOpenBatchFiles: (files: File[]) => void;
  onOpenJob: (job: JobRecord) => void;
  onOpenLog: (jobId: string) => void;
  onAskDelete: (job: JobRecord) => void;
  onRefreshGlobal: () => void;
  onNotify: (msg: string, kind: 'success' | 'error' | 'warning') => void;
}

export function DashboardPage({
  stats,
  onNavigate,
  onOpenStaged,
  onOpenBatchFiles,
  onOpenJob,
  onOpenLog,
  onAskDelete,
  onRefreshGlobal,
  onNotify,
}: DashboardPageProps) {
  const [recent, setRecent] = useState<JobRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploadPct, setUploadPct] = useState<number | null>(null);

  const loadRecent = async () => {
    setLoading(true);
    try {
      const res = await api.listJobs({ page: 1, page_size: 8 });
      setRecent(res.items);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Failed to load recent jobs', 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadRecent();
  }, []);

  const handleFiles = async (files: File[]) => {
    if (files.length > 1) {
      onOpenBatchFiles(files);
      return;
    }
    const f = files[0];
    const kind: MediaType | null = inferMediaTypeFromName(f.name);
    if (!kind) {
      onNotify('Unsupported file extension. Supported: JPG, PNG, WebP, BMP, MP4, MOV, MKV.', 'error');
      return;
    }
    setUploadPct(0);
    try {
      const staged = await uploadWithProgress(f, setUploadPct);
      onOpenStaged(staged, staged.media_type === 'video' ? 'video-studio' : 'image-studio');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Upload failed', 'error');
    } finally {
      setUploadPct(null);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div className="page-header">
        <div className="hero-brand">
          <div className="hero-logo-tile">
            <img src="/logo.png" alt="GeminiClearFrame" />
          </div>
          <div>
            <h2 className="page-title">GeminiClearFrame Studio</h2>
            <p className="page-desc">
              Local workbench for visible watermark restoration, 4K scaling &amp; AI provenance.
            </p>
          </div>
        </div>
        <div className="btn-row">
          <button type="button" className="btn" onClick={() => onNavigate('image-studio')}>
            <FileImage size={15} />
            Image Studio
          </button>
          <button type="button" className="btn" onClick={() => onNavigate('video-studio')}>
            <FileVideo size={15} />
            Video Studio
          </button>
          <button type="button" className="btn btn-primary" onClick={() => onNavigate('batch')}>
            <Layers size={15} />
            Batch Queue
          </button>
        </div>
      </div>

      <div className="stat-grid">
        <div className="stat-card">
          <div className="stat-top">
            <span>Total Processed</span>
            <Activity size={15} />
          </div>
          <div className="stat-val">{stats?.processed ?? 0}</div>
        </div>
        <div className="stat-card">
          <div className="stat-top">
            <span>Images</span>
            <FileImage size={15} />
          </div>
          <div className="stat-val">{stats?.images_count ?? 0}</div>
        </div>
        <div className="stat-card">
          <div className="stat-top">
            <span>Videos</span>
            <FileVideo size={15} />
          </div>
          <div className="stat-val">{stats?.videos_count ?? 0}</div>
        </div>
        <div className="stat-card">
          <div className="stat-top">
            <span>Successful</span>
            <CheckCircle2 size={15} className="text-success" />
          </div>
          <div className="stat-val text-success">{stats?.succeeded ?? 0}</div>
        </div>
        <div className="stat-card">
          <div className="stat-top">
            <span>Failed</span>
            <XCircle size={15} className="text-danger" />
          </div>
          <div className="stat-val text-danger">{stats?.failed ?? 0}</div>
        </div>
        <div className="stat-card">
          <div className="stat-top">
            <span>Active Jobs</span>
            <Activity size={15} className="text-accent" />
          </div>
          <div className="stat-val text-accent">{stats?.active ?? 0}</div>
        </div>
        <div className="stat-card">
          <div className="stat-top">
            <span>Local Storage</span>
            <HardDrive size={15} />
          </div>
          <div className="stat-val" style={{ fontSize: 19 }}>
            {formatBytes(stats?.storage_bytes ?? 0)}
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Quick Launch Media Upload</h3>
            <p className="card-subtitle">
              Drop a single image or video to open its Studio, or drop multiple files for Batch
              Processing
            </p>
          </div>
        </div>
        <Dropzone
          title="Drop media files here, or click to browse"
          subtitle="Images: JPG, PNG, WebP, BMP (up to 100 MB) · Videos: MP4, MOV, MKV (up to 2 GB)"
          accept=".jpg,.jpeg,.png,.webp,.bmp,.mp4,.mov,.mkv"
          multiple
          uploadingPct={uploadPct}
          onFiles={handleFiles}
        />
      </div>

      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Recent Processing Activity</h3>
            <p className="card-subtitle">Live records from local SQLite job history</p>
          </div>
          <div className="btn-row">
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => {
                loadRecent();
                onRefreshGlobal();
              }}
            >
              <RefreshCw size={13} />
              Refresh
            </button>
            <button type="button" className="btn btn-sm" onClick={() => onNavigate('history')}>
              View All History
            </button>
          </div>
        </div>

        {loading ? (
          <div className="empty-state">Loading local history...</div>
        ) : recent.length === 0 ? (
          <div className="empty-state">
            <img src="/logo.png" alt="GeminiClearFrame" className="empty-logo" />
            <div>No jobs recorded yet. Upload an image or video above to get started.</div>
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>File</th>
                  <th>Mode</th>
                  <th>Dimensions</th>
                  <th>Status</th>
                  <th>Duration</th>
                  <th>Created</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {recent.map((job) => (
                  <tr key={job.id}>
                    <td>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                        <div className="thumb-box">
                          {job.media_type === 'image' ? (
                            <img
                              src={
                                job.has_output
                                  ? `/api/jobs/${encodeURIComponent(job.id)}/output?t=${encodeURIComponent(job.finished_at || '')}`
                                  : `/api/jobs/${encodeURIComponent(job.id)}/input`
                              }
                              alt=""
                              loading="lazy"
                            />
                          ) : (
                            <FileVideo size={16} />
                          )}
                        </div>
                        <div style={{ minWidth: 0 }}>
                          <div style={{ fontWeight: 600 }}>{job.filename}</div>
                          <div className="muted mono" style={{ fontSize: 11.5 }}>
                            {formatBytes(job.size_bytes)}
                            {job.output_size_bytes ? ` → ${formatBytes(job.output_size_bytes)}` : ''}
                          </div>
                        </div>
                      </div>
                    </td>
                    <td>{formatModeLabel(job.mode)}</td>
                    <td className="mono" style={{ fontSize: 12 }}>
                      {formatDimensions(job.input_info)}
                      {job.output_info?.width ? ` → ${formatDimensions(job.output_info)}` : ''}
                    </td>
                    <td>
                      <span className={`pill ${job.status}`}>{formatStatusLabel(job.status)}</span>
                    </td>
                    <td className="mono" style={{ fontSize: 12 }}>
                      {formatDurationMs(job.duration_ms)}
                    </td>
                    <td className="muted" style={{ fontSize: 12 }}>
                      {formatDate(job.created_at)}
                    </td>
                    <td>
                      <div className="btn-row">
                        <button type="button" className="btn btn-sm" onClick={() => onOpenJob(job)}>
                          Open
                        </button>
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={() => onOpenLog(job.id)}
                        >
                          <Terminal size={12} />
                        </button>
                        {job.has_output && (
                          <a
                            className="btn btn-sm"
                            href={`/api/jobs/${encodeURIComponent(job.id)}/output?download=1`}
                          >
                            <Download size={12} />
                          </a>
                        )}
                        {(job.status === 'failed' ||
                          job.status === 'skipped' ||
                          job.status === 'cancelled') && (
                          <button
                            type="button"
                            className="btn btn-sm"
                            onClick={async () => {
                              await api.retryJob(job.id);
                              loadRecent();
                              onRefreshGlobal();
                            }}
                          >
                            <RotateCcw size={12} />
                          </button>
                        )}
                        <button
                          type="button"
                          className="btn btn-sm btn-danger"
                          onClick={() => onAskDelete(job)}
                        >
                          <Trash2 size={12} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
