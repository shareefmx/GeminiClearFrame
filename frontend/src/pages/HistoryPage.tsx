import { useEffect, useState } from 'react';
import {
  Archive,
  Download,
  FileVideo,
  FolderSearch,
  RotateCcw,
  ShieldAlert,
  Square,
  Terminal,
  Trash2,
} from 'lucide-react';
import type { JobRecord } from '../types';
import { api } from '../api';
import {
  formatBytes,
  formatDate,
  formatDimensions,
  formatDurationMs,
  formatModeLabel,
  formatStatusLabel,
} from '../utils/format';

interface HistoryPageProps {
  onOpenJob: (job: JobRecord) => void;
  onInspectMetadata: (jobId: string) => void;
  onOpenLog: (jobId: string) => void;
  onAskDelete: (job: JobRecord) => void;
  onRefreshGlobal: () => void;
  onNotify: (msg: string, kind: 'success' | 'error' | 'warning') => void;
}

export function HistoryPage({
  onOpenJob,
  onInspectMetadata,
  onOpenLog,
  onAskDelete,
  onRefreshGlobal,
  onNotify,
}: HistoryPageProps) {
  const [items, setItems] = useState<JobRecord[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('');
  const [mediaType, setMediaType] = useState('');
  const [sort, setSort] = useState('created_at:desc');
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const pageSize = 15;

  const load = async () => {
    setLoading(true);
    const [sortBy, sortDir] = sort.split(':');
    try {
      const res = await api.listJobs({
        search,
        status,
        media_type: mediaType,
        sort_by: sortBy,
        sort_dir: sortDir,
        page,
        page_size: pageSize,
      });
      setItems(res.items);
      setTotal(res.total);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Failed to load history', 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [search, status, mediaType, sort, page]);

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  const handleBulkExport = async () => {
    if (selectedIds.length === 0) return;
    try {
      const resp = await fetch('/api/export', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ job_ids: selectedIds, filename: 'geminiclearframe_selected.zip' }),
      });
      if (!resp.ok) throw new Error('No completed outputs among selected jobs.');
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'geminiclearframe_selected.zip';
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Export failed', 'error');
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <div className="page-header">
        <div>
          <h2 className="page-title">Processing History</h2>
          <p className="page-desc">
            Search, filter, sort, inspect logs, export ZIP bundles, or remove job records. Original
            external user files are never deleted.
          </p>
        </div>
        {selectedIds.length > 0 && (
          <button type="button" className="btn btn-primary" onClick={handleBulkExport}>
            <Archive size={14} />
            Export Selected ({selectedIds.length})
          </button>
        )}
      </div>

      <div className="card">
        <div className="toolbar">
          <input
            type="search"
            className="input"
            placeholder="Search filename, mode, or SHA-256..."
            value={search}
            onChange={(e) => {
              setPage(1);
              setSearch(e.target.value);
            }}
          />
          <select
            className="select"
            value={status}
            onChange={(e) => {
              setPage(1);
              setStatus(e.target.value);
            }}
          >
            <option value="">All Statuses</option>
            <option value="completed">Completed</option>
            <option value="skipped">Skipped</option>
            <option value="failed">Failed</option>
            <option value="cancelled">Cancelled</option>
            <option value="running">Processing</option>
            <option value="queued">Queued</option>
          </select>
          <select
            className="select"
            value={mediaType}
            onChange={(e) => {
              setPage(1);
              setMediaType(e.target.value);
            }}
          >
            <option value="">All Media</option>
            <option value="image">Images</option>
            <option value="video">Videos</option>
          </select>
          <select
            className="select"
            value={sort}
            onChange={(e) => {
              setPage(1);
              setSort(e.target.value);
            }}
          >
            <option value="created_at:desc">Newest first</option>
            <option value="created_at:asc">Oldest first</option>
            <option value="filename:asc">Filename (A–Z)</option>
            <option value="size_bytes:desc">Largest first</option>
            <option value="duration_ms:desc">Slowest first</option>
          </select>
        </div>

        {loading ? (
          <div className="empty-state">Loading history...</div>
        ) : items.length === 0 ? (
          <div className="empty-state">
            <img src="/logo.png" alt="GeminiClearFrame" className="empty-logo" />
            <div>No matching history entries found.</div>
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th style={{ width: 32 }} />
                  <th>File</th>
                  <th>Mode</th>
                  <th>Dimensions</th>
                  <th>Duration</th>
                  <th>Status</th>
                  <th>Created</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {items.map((job) => (
                  <tr key={job.id}>
                    <td>
                      <input
                        type="checkbox"
                        checked={selectedIds.includes(job.id)}
                        onChange={(e) => {
                          setSelectedIds((prev) =>
                            e.target.checked
                              ? [...prev, job.id]
                              : prev.filter((id) => id !== job.id),
                          );
                        }}
                        aria-label={`Select ${job.filename}`}
                      />
                    </td>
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
                    <td className="mono" style={{ fontSize: 12 }}>
                      {formatDurationMs(job.duration_ms)}
                    </td>
                    <td>
                      <span className={`pill ${job.status}`}>
                        {formatStatusLabel(job.status)} ({job.progress}%)
                      </span>
                    </td>
                    <td className="muted" style={{ fontSize: 12 }}>
                      {formatDate(job.created_at)}
                    </td>
                    <td>
                      <div className="btn-row">
                        <button type="button" className="btn btn-sm" onClick={() => onOpenJob(job)}>
                          Compare
                        </button>
                        <button
                          type="button"
                          className="btn btn-sm"
                          title="Inspect metadata"
                          onClick={() => onInspectMetadata(job.id)}
                        >
                          <ShieldAlert size={12} />
                        </button>
                        <button
                          type="button"
                          className="btn btn-sm"
                          title="View live log"
                          onClick={() => onOpenLog(job.id)}
                        >
                          <Terminal size={12} />
                        </button>
                        {job.has_output && (
                          <>
                            <a
                              className="btn btn-sm"
                              title="Download"
                              href={`/api/jobs/${encodeURIComponent(job.id)}/output?download=1`}
                            >
                              <Download size={12} />
                            </a>
                            <button
                              type="button"
                              className="btn btn-sm"
                              title="Reveal in file manager"
                              onClick={() => api.revealJob(job.id)}
                            >
                              <FolderSearch size={12} />
                            </button>
                          </>
                        )}
                        {['queued', 'running'].includes(job.status) && (
                          <button
                            type="button"
                            className="btn btn-sm btn-danger"
                            onClick={async () => {
                              await api.cancelJob(job.id);
                              load();
                              onRefreshGlobal();
                            }}
                          >
                            <Square size={12} />
                          </button>
                        )}
                        {['failed', 'skipped', 'cancelled'].includes(job.status) && (
                          <button
                            type="button"
                            className="btn btn-sm"
                            onClick={async () => {
                              await api.retryJob(job.id);
                              load();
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

        <div className="pagination">
          <span className="muted">
            Page {page} of {totalPages} ({total} total)
          </span>
          <div className="btn-row">
            <button
              type="button"
              className="btn btn-sm"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
            >
              Previous
            </button>
            <button
              type="button"
              className="btn btn-sm"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
