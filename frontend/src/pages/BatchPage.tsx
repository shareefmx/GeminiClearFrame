import { useEffect, useState } from 'react';
import {
  Archive,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  Square,
  Trash2,
} from 'lucide-react';
import type {
  BatchSummary,
  EditOptionsState,
  JobMode,
  MetadataFieldsState,
  PrivacyOptionsState,
  StagedMedia,
} from '../types';
import { ApiError, api, uploadWithProgress } from '../api';
import { Dropzone } from '../components/Dropzone';
import {
  DEFAULT_EDIT_STATE,
  DEFAULT_METADATA_STATE,
  DEFAULT_PRIVACY_STATE,
  DEFAULT_WM_CONFIG,
  MediaControlsPanel,
  type WatermarkEngineConfig,
} from '../components/MediaControlsPanel';
import { formatBytes, formatDimensions, formatStatusLabel, inferMediaTypeFromName } from '../utils/format';

interface BatchPageProps {
  initialFiles?: File[];
  queuePaused: boolean;
  onClearInitialFiles?: () => void;
  onOpenLog: (jobId: string) => void;
  onRefreshGlobal: () => void;
  onNotify: (msg: string, kind: 'success' | 'error' | 'warning') => void;
}

export function BatchPage({
  initialFiles,
  queuePaused,
  onClearInitialFiles,
  onOpenLog,
  onRefreshGlobal,
  onNotify,
}: BatchPageProps) {
  const [stagedItems, setStagedItems] = useState<StagedMedia[]>([]);
  const [perFileMode, setPerFileMode] = useState<Record<string, JobMode>>({});
  const [batches, setBatches] = useState<BatchSummary[]>([]);
  const [batchName, setBatchName] = useState('Studio Batch');
  const [mode, setMode] = useState<JobMode>('watermark');
  const [edit, setEdit] = useState<EditOptionsState>(DEFAULT_EDIT_STATE);
  const [wm, setWm] = useState<WatermarkEngineConfig>(DEFAULT_WM_CONFIG);
  const [metadata, setMetadata] = useState<MetadataFieldsState>(DEFAULT_METADATA_STATE);
  const [privacy, setPrivacy] = useState<PrivacyOptionsState>(DEFAULT_PRIVACY_STATE);
  const [uploadPct, setUploadPct] = useState<number | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const loadBatches = async () => {
    try {
      const res = await api.listBatches();
      setBatches(res.items);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadBatches();
  }, []);

  // Poll when any batch has active jobs
  useEffect(() => {
    const hasActive = batches.some((b) => b.active > 0);
    if (!hasActive) return;
    const t = window.setInterval(() => {
      loadBatches();
      onRefreshGlobal();
    }, 1200);
    return () => window.clearInterval(t);
  }, [batches, onRefreshGlobal]);

  const stageFiles = async (files: File[]) => {
    const valid = files.filter((f) => inferMediaTypeFromName(f.name) !== null);
    if (valid.length === 0) {
      onNotify('No supported image/video files selected.', 'error');
      return;
    }
    const added: StagedMedia[] = [];
    for (let i = 0; i < valid.length; i++) {
      setUploadPct(Math.round(((i + 0.5) / valid.length) * 100));
      try {
        const res = await uploadWithProgress(valid[i]);
        added.push(res);
      } catch (err) {
        onNotify(
          `${valid[i].name}: ${err instanceof Error ? err.message : 'Upload failed'}`,
          'error',
        );
      }
    }
    setUploadPct(null);
    if (added.length > 0) {
      setStagedItems((prev) => [...prev, ...added]);
    }
  };

  useEffect(() => {
    if (initialFiles && initialFiles.length > 0) {
      stageFiles(initialFiles);
      onClearInitialFiles?.();
    }
  }, [initialFiles]);

  const submitBatch = async (confirmC2pa = false) => {
    if (stagedItems.length === 0) return;
    setSubmitting(true);
    try {
      await api.createBatch({
        name: batchName.trim() || 'Studio Batch',
        shared_options: {
          mode,
          denoise: wm.denoise,
          threshold: wm.threshold,
          auto_fallback: wm.auto_fallback,
          edit,
          metadata,
          privacy: { ...privacy, confirm_c2pa_invalidation: confirmC2pa },
        },
        items: stagedItems.map((item) => ({
          media_id: item.media_id,
          options: perFileMode[item.media_id] ? { mode: perFileMode[item.media_id] } : undefined,
        })),
        confirm_c2pa_invalidation: confirmC2pa,
      });
      setStagedItems([]);
      setPerFileMode({});
      onNotify('Batch queued for processing.', 'success');
      loadBatches();
      onRefreshGlobal();
    } catch (err) {
      if (err instanceof ApiError && err.requiresC2paConfirmation) {
        onNotify('C2PA Credentials found on a batch item; re-click to confirm invalidation.', 'warning');
      } else {
        onNotify(err instanceof Error ? err.message : 'Batch submission failed', 'error');
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <div className="page-header">
        <div>
          <h2 className="page-title">Batch Processing</h2>
          <p className="page-desc">
            Queue multiple images or videos (or an entire folder) with shared defaults and per-file
            mode overrides.
          </p>
        </div>
        <div className="btn-row">
          {queuePaused ? (
            <button
              type="button"
              className="btn btn-primary"
              onClick={async () => {
                await api.resumeQueue();
                onRefreshGlobal();
                loadBatches();
              }}
            >
              <Play size={14} />
              Resume Queue
            </button>
          ) : (
            <button
              type="button"
              className="btn"
              onClick={async () => {
                await api.pauseQueue();
                onRefreshGlobal();
              }}
            >
              <Pause size={14} />
              Pause Dispatch
            </button>
          )}
          <button type="button" className="btn" onClick={loadBatches}>
            <RefreshCw size={14} />
            Refresh
          </button>
        </div>
      </div>

      <div className="studio-grid">
        <div className="studio-main">
          <div className="card">
            <Dropzone
              title="Drop multiple images/videos here, or select a folder"
              subtitle="Images run in bounded worker pool; videos process sequentially to protect system memory"
              accept=".jpg,.jpeg,.png,.webp,.bmp,.mp4,.mov,.mkv"
              multiple
              allowFolder
              uploadingPct={uploadPct}
              onFiles={stageFiles}
            />
          </div>

          {stagedItems.length > 0 && (
            <div className="card">
              <div className="card-header">
                <div>
                  <h3 className="card-title">Staged Batch Queue ({stagedItems.length} files)</h3>
                  <p className="card-subtitle">Optionally override processing mode per file</p>
                </div>
                <button
                  type="button"
                  className="btn btn-sm btn-danger"
                  onClick={() => setStagedItems([])}
                >
                  Clear All
                </button>
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>File</th>
                      <th>Type</th>
                      <th>Dimensions</th>
                      <th>Mode Override</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {stagedItems.map((item) => (
                      <tr key={item.media_id}>
                        <td>
                          <div style={{ fontWeight: 600 }}>{item.filename}</div>
                          <div className="muted mono" style={{ fontSize: 11.5 }}>
                            {formatBytes(item.size_bytes)}
                          </div>
                        </td>
                        <td>{item.media_type}</td>
                        <td className="mono" style={{ fontSize: 12 }}>
                          {formatDimensions(item.info)}
                        </td>
                        <td>
                          <select
                            className="select"
                            value={perFileMode[item.media_id] || ''}
                            onChange={(e) => {
                              const val = e.target.value as JobMode | '';
                              setPerFileMode((prev) => {
                                const next = { ...prev };
                                if (!val) delete next[item.media_id];
                                else next[item.media_id] = val;
                                return next;
                              });
                            }}
                          >
                            <option value="">Use shared ({mode})</option>
                            <option value="watermark">Watermark</option>
                            <option value="watermark_and_edit">Clean + Enhance</option>
                            <option value="edit">Enhance Only</option>
                          </select>
                        </td>
                        <td>
                          <button
                            type="button"
                            className="btn btn-sm btn-danger"
                            onClick={() =>
                              setStagedItems((prev) =>
                                prev.filter((x) => x.media_id !== item.media_id),
                              )
                            }
                          >
                            <Trash2 size={12} />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          <div className="card">
            <div className="card-header">
              <div>
                <h3 className="card-title">Batch Runs</h3>
                <p className="card-subtitle">Overall &amp; per-file batch progress</p>
              </div>
            </div>
            {batches.length === 0 ? (
              <div className="empty-state">
                <img src="/logo.png" alt="GeminiClearFrame" className="empty-logo" />
                <div>No batches submitted yet.</div>
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                {batches.map((b) => (
                  <div
                    key={b.id}
                    style={{
                      border: '1px solid var(--border)',
                      borderRadius: 10,
                      padding: 14,
                      background: 'var(--bg-subtle)',
                    }}
                  >
                    <div className="card-header" style={{ marginBottom: 8 }}>
                      <div>
                        <div style={{ fontWeight: 600 }}>{b.name}</div>
                        <div className="muted mono" style={{ fontSize: 12 }}>
                          {b.completed}/{b.total_count} completed · {b.active} active · {b.failed}{' '}
                          failed · {b.skipped} skipped
                        </div>
                      </div>
                      <div className="btn-row">
                        {b.active > 0 && (
                          <button
                            type="button"
                            className="btn btn-sm btn-danger"
                            onClick={async () => {
                              await api.cancelBatch(b.id);
                              loadBatches();
                            }}
                          >
                            <Square size={12} />
                            Cancel Batch
                          </button>
                        )}
                        {(b.failed > 0 || b.skipped > 0 || b.cancelled > 0) && (
                          <button
                            type="button"
                            className="btn btn-sm"
                            onClick={async () => {
                              await api.retryBatch(b.id);
                              loadBatches();
                            }}
                          >
                            <RotateCcw size={12} />
                            Retry Failed
                          </button>
                        )}
                        {b.completed > 0 && (
                          <a
                            className="btn btn-sm btn-primary"
                            href={`/api/batches/${encodeURIComponent(b.id)}/export`}
                          >
                            <Archive size={12} />
                            Export ZIP
                          </a>
                        )}
                      </div>
                    </div>

                    <div className="progress-track" style={{ marginBottom: 10 }}>
                      <div
                        className={`progress-fill ${b.active === 0 && b.completed > 0 ? 'done' : ''}`}
                        style={{ width: `${b.overall_progress}%` }}
                      />
                    </div>

                    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                      {b.jobs.map((j) => (
                        <div
                          key={j.id}
                          style={{
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'space-between',
                            gap: 10,
                            fontSize: 12.5,
                            padding: '6px 8px',
                            borderRadius: 6,
                            background: 'var(--surface)',
                            border: '1px solid var(--border)',
                          }}
                        >
                          <span style={{ fontWeight: 500, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis' }}>
                            {j.filename}
                          </span>
                          <div className="btn-row">
                            <span className="mono muted">{j.progress}%</span>
                            <span className={`pill ${j.status}`}>{formatStatusLabel(j.status)}</span>
                            <button
                              type="button"
                              className="btn btn-sm"
                              onClick={() => onOpenLog(j.id)}
                            >
                              Log
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        <aside className="studio-side">
          <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <h3 className="card-title">Shared Batch Settings</h3>
            <label className="field">
              <span className="field-label">Batch Name</span>
              <input
                type="text"
                className="input"
                value={batchName}
                onChange={(e) => setBatchName(e.target.value)}
              />
            </label>
            <MediaControlsPanel
              mediaType="image"
              mode={mode}
              onModeChange={setMode}
              edit={edit}
              onEditChange={(patch) => setEdit((prev) => ({ ...prev, ...patch }))}
              wm={wm}
              onWmChange={(patch) => setWm((prev) => ({ ...prev, ...patch }))}
              metadata={metadata}
              onMetadataChange={(patch) => setMetadata((prev) => ({ ...prev, ...patch }))}
              privacy={privacy}
              onPrivacyChange={(patch) => setPrivacy((prev) => ({ ...prev, ...patch }))}
            />
            <button
              type="button"
              className="btn btn-primary"
              disabled={stagedItems.length === 0 || submitting}
              onClick={() => submitBatch(false)}
            >
              <Play size={14} />
              {submitting ? 'Submitting Batch...' : `Start Batch (${stagedItems.length})`}
            </button>
          </div>
        </aside>
      </div>
    </div>
  );
}
