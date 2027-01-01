import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Download,
  FolderSearch,
  Play,
  RotateCcw,
  ScanSearch,
  ShieldAlert,
  Sparkles,
  Square,
  Terminal,
} from 'lucide-react';
import type {
  DetectionResult,
  EditOptionsState,
  JobMode,
  JobRecord,
  MediaType,
  MetadataFieldsState,
  PrivacyOptionsState,
  StagedMedia,
} from '../types';
import { ApiError, api, uploadWithProgress } from '../api';
import { Dropzone } from '../components/Dropzone';
import { ImageCompare } from '../components/ImageCompare';
import { VideoCompare } from '../components/VideoCompare';
import {
  DEFAULT_EDIT_STATE,
  DEFAULT_METADATA_STATE,
  DEFAULT_PRIVACY_STATE,
  DEFAULT_WM_CONFIG,
  MediaControlsPanel,
  type WatermarkEngineConfig,
} from '../components/MediaControlsPanel';
import {
  computeTargetDimensions,
  formatBytes,
  formatDimensions,
  formatDurationMs,
  formatStatusLabel,
  inferMediaTypeFromName,
} from '../utils/format';

interface MediaStudioPageProps {
  studioKind: MediaType;
  initialStaged?: StagedMedia | null;
  initialJob?: JobRecord | null;
  onClearInitial?: () => void;
  onOpenLog: (jobId: string) => void;
  onInspectMetadata: (jobId: string) => void;
  onRefreshGlobal: () => void;
  onNotify: (msg: string, kind: 'success' | 'error' | 'warning') => void;
}

export function MediaStudioPage({
  studioKind,
  initialStaged,
  initialJob,
  onClearInitial,
  onOpenLog,
  onInspectMetadata,
  onRefreshGlobal,
  onNotify,
}: MediaStudioPageProps) {
  const [staged, setStaged] = useState<StagedMedia | null>(initialStaged || null);
  const [activeJob, setActiveJob] = useState<JobRecord | null>(initialJob || null);
  const [uploadPct, setUploadPct] = useState<number | null>(null);
  const [mode, setMode] = useState<JobMode>('watermark');
  const [edit, setEdit] = useState<EditOptionsState>(DEFAULT_EDIT_STATE);
  const [wm, setWm] = useState<WatermarkEngineConfig>(DEFAULT_WM_CONFIG);
  const [metadata, setMetadata] = useState<MetadataFieldsState>(DEFAULT_METADATA_STATE);
  const [privacy, setPrivacy] = useState<PrivacyOptionsState>(DEFAULT_PRIVACY_STATE);
  const [detection, setDetection] = useState<DetectionResult | null>(
    initialStaged?.provenance?.visible_detection || null,
  );
  const [submitting, setSubmitting] = useState(false);
  const [c2paPromptPending, setC2paPromptPending] = useState(false);

  const isImage = studioKind === 'image';

  useEffect(() => {
    if (initialStaged && initialStaged.media_type === studioKind) {
      setStaged(initialStaged);
      setActiveJob(null);
      setDetection(initialStaged.provenance?.visible_detection || null);
      onClearInitial?.();
    }
  }, [initialStaged, studioKind, onClearInitial]);

  useEffect(() => {
    if (initialJob && initialJob.media_type === studioKind) {
      setActiveJob(initialJob);
      setStaged(null);
      const det = (initialJob.detection_evidence as { detection?: DetectionResult } | undefined)
        ?.detection;
      setDetection(det || null);
      onClearInitial?.();
    }
  }, [initialJob, studioKind, onClearInitial]);

  // Poll active job cleanly when queued/running
  useEffect(() => {
    if (!activeJob || !['queued', 'running'].includes(activeJob.status)) return;
    const timer = window.setInterval(async () => {
      try {
        const fresh = await api.getJob(activeJob.id);
        setActiveJob(fresh);
        if (!['queued', 'running'].includes(fresh.status)) {
          onRefreshGlobal();
        }
      } catch {
        // ignore transient poll errors
      }
    }, 850);
    return () => window.clearInterval(timer);
  }, [activeJob, onRefreshGlobal]);

  const handleUpload = async (files: File[]) => {
    const f = files[0];
    const kind = inferMediaTypeFromName(f.name);
    if (kind !== studioKind) {
      onNotify(
        isImage
          ? 'Please select a valid image (JPG, PNG, WebP, BMP).'
          : 'Please select a valid video (MP4, MOV, MKV).',
        'error',
      );
      return;
    }
    setUploadPct(0);
    try {
      const uploaded = await uploadWithProgress(f, setUploadPct);
      setStaged(uploaded);
      setActiveJob(null);
      setDetection(uploaded.provenance?.visible_detection || null);
      setC2paPromptPending(false);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Upload failed', 'error');
    } finally {
      setUploadPct(null);
    }
  };

  const handleRunInspect = async () => {
    if (!staged && !activeJob) return;
    try {
      const res = await api.inspectWatermark({
        mediaId: staged?.media_id,
        jobId: activeJob?.id,
        threshold: wm.threshold,
        region: wm.region,
      });
      setDetection(res.detection);
      onNotify(
        res.detection.detected
          ? `Detected candidate corner mark (${Math.round(res.detection.confidence * 100)}% confidence)`
          : 'Detection inconclusive / below confidence threshold',
        res.detection.detected ? 'success' : 'warning',
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Inspection failed', 'error');
    }
  };

  const buildPayload = (confirmC2pa: boolean) => ({
    mode,
    ...(isImage
      ? {
          denoise: wm.denoise,
          sigma: wm.sigma,
          strength: wm.strength,
          threshold: wm.threshold,
          force: wm.force,
          legacy: wm.legacy,
          no_legacy: wm.no_legacy,
          force_small: wm.force_small,
          force_large: wm.force_large,
          region: wm.region,
          snap: wm.snap,
          restoration_method: wm.restoration_method,
        }
      : {
          mark: wm.mark,
          variant: wm.variant,
          threshold: wm.threshold,
          region: wm.region,
          snap: wm.snap,
          auto_fallback: wm.auto_fallback,
          ml: wm.ml,
          cpu: wm.cpu,
          force: wm.force,
          legacy: wm.legacy,
        }),
    confirm_c2pa_invalidation: confirmC2pa,
    edit,
    metadata,
    privacy: { ...privacy, confirm_c2pa_invalidation: confirmC2pa },
  });

  const handleProcess = async (confirmC2pa = false) => {
    if (!staged) return;
    setSubmitting(true);
    setC2paPromptPending(false);
    try {
      const opts = buildPayload(confirmC2pa);
      const job = isImage
        ? await api.processImage(staged.media_id, opts)
        : await api.processVideo(staged.media_id, opts);
      setActiveJob(job);
      onOpenLog(job.id);
      onRefreshGlobal();
    } catch (err) {
      if (err instanceof ApiError && err.requiresC2paConfirmation) {
        setC2paPromptPending(true);
        onNotify(err.message, 'warning');
      } else {
        onNotify(err instanceof Error ? err.message : 'Failed to start job', 'error');
      }
    } finally {
      setSubmitting(false);
    }
  };

  const previewFilterCss =
    !activeJob && mode !== 'watermark'
      ? `brightness(${(edit.brightness * Math.pow(2, edit.exposure * 0.45)).toFixed(2)}) contrast(${edit.contrast.toFixed(2)}) saturate(${edit.saturation.toFixed(2)})`
      : undefined;

  const activeInfo = activeJob?.input_info || staged?.info;
  const projectedDims =
    activeInfo?.width && activeInfo?.height && mode !== 'watermark'
      ? computeTargetDimensions(activeInfo.width, activeInfo.height, edit.resolution, !isImage)
      : null;

  const beforeUrl = activeJob
    ? `/api/jobs/${encodeURIComponent(activeJob.id)}/input`
    : staged
      ? `/api/media/${encodeURIComponent(staged.media_id)}/preview`
      : '';
  const afterUrl =
    activeJob && activeJob.has_output
      ? `/api/jobs/${encodeURIComponent(activeJob.id)}/output?t=${encodeURIComponent(activeJob.finished_at || '')}`
      : null;

  const detectedBox =
    detection?.region ||
    ((activeJob?.detection_evidence as { region?: [number, number, number, number] } | undefined)
      ?.region ??
      null);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <div className="page-header">
        <div>
          <h2 className="page-title">{isImage ? 'Image Studio' : 'Video Studio'}</h2>
          <p className="page-desc">
            {isImage
              ? 'Upload, inspect provenance & corner marks, restore pixels, adjust clarity/exposure/crop, and compare before/after.'
              : 'Upload MP4/MOV/MKV, remove corner marks, trim/speed/scale up to 4K with audio preserved, and compare players.'}
          </p>
        </div>
        {(staged || activeJob) && (
          <div className="btn-row">
            <button type="button" className="btn btn-sm" onClick={handleRunInspect}>
              <ScanSearch size={14} />
              Scan Watermark Evidence
            </button>
            {activeJob && (
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => onInspectMetadata(activeJob.id)}
              >
                <ShieldAlert size={14} />
                Inspect Metadata
              </button>
            )}
          </div>
        )}
      </div>

      <div className="studio-grid">
        <div className="studio-main">
          <div className="card">
            <Dropzone
              title={
                staged
                  ? `Loaded: ${staged.filename} (${formatBytes(staged.size_bytes)})`
                  : isImage
                    ? 'Drop an image here, or click to select'
                    : 'Drop a video here, or click to select'
              }
              subtitle={
                isImage
                  ? 'Supports JPG, JPEG, PNG, WebP, BMP up to 100 MB'
                  : 'Supports MP4, MOV, MKV up to 2 GB · Audio preserved by default'
              }
              accept={isImage ? '.jpg,.jpeg,.png,.webp,.bmp' : '.mp4,.mov,.mkv'}
              uploadingPct={uploadPct}
              onFiles={handleUpload}
            />
          </div>

          {staged?.provenance?.c2pa?.present && (
            <div className="notice-box warning" style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
              <AlertTriangle size={18} style={{ flexShrink: 0 }} />
              <div style={{ flex: 1 }}>
                <strong>C2PA Content Credentials Detected:</strong> Modifying pixels or altering
                metadata will invalidate the embedded cryptographic signature.
              </div>
            </div>
          )}

          {detection && (
            <div className="card">
              <div className="card-header" style={{ marginBottom: 8 }}>
                <div>
                  <h3 className="card-title">Watermark Detection Evidence</h3>
                  <p className="card-subtitle">
                    {detection.detected
                      ? `Candidate detected (${Math.round(detection.confidence * 100)}% confidence)`
                      : detection.inconclusive_reason || 'No mark exceeded confidence threshold'}
                  </p>
                </div>
                <span className={`pill ${detection.detected ? 'completed' : 'skipped'}`}>
                  {detection.detected ? 'Candidate Found' : 'Inconclusive'}
                </span>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12.5 }}>
                {detection.evidence.map((line, i) => (
                  <div key={i} className="mono muted">
                    • {line}
                  </div>
                ))}
                <div style={{ marginTop: 4 }}>{detection.recommendation}</div>
              </div>
            </div>
          )}

          <div className="card">
            <div className="card-header">
              <div>
                <h3 className="card-title">
                  {afterUrl ? 'Before & After Comparison' : 'Media Preview & Inspection'}
                </h3>
                <p className="card-subtitle">
                  {activeJob
                    ? `${activeJob.filename} · ${formatStatusLabel(activeJob.status)} (${activeJob.progress}%)`
                    : staged
                      ? `${staged.filename} · ${formatDimensions(staged.info)} · ${staged.info.format || ''}`
                      : 'Upload media to begin the 8-step studio workflow'}
                </p>
              </div>
              {activeJob && (
                <span className={`pill ${activeJob.status}`}>
                  {formatStatusLabel(activeJob.status)} ({activeJob.progress}%)
                </span>
              )}
            </div>

            {!beforeUrl ? (
              <div className="empty-state">
                <img src="/logo.png" alt="GeminiClearFrame" className="empty-logo" />
                <div>
                  Select {isImage ? 'an image' : 'a video'} above to inspect dimensions, provenance,
                  and preview enhancements before processing.
                </div>
              </div>
            ) : isImage ? (
              <ImageCompare
                beforeUrl={beforeUrl}
                afterUrl={afterUrl}
                inputInfo={activeJob?.input_info || staged?.info}
                outputInfo={activeJob?.output_info}
                watermarkRegion={detectedBox}
                previewFilterCss={previewFilterCss}
              />
            ) : (
              <VideoCompare
                beforeUrl={beforeUrl}
                afterUrl={afterUrl}
                inputInfo={activeJob?.input_info || staged?.info}
                outputInfo={activeJob?.output_info}
                inputSizeBytes={activeJob?.size_bytes ?? staged?.size_bytes}
                outputSizeBytes={activeJob?.output_size_bytes}
              />
            )}
          </div>
        </div>

        <aside className="studio-side">
          <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div>
              <h3 className="card-title">Pipeline Configuration</h3>
              <p className="card-subtitle">
                {projectedDims
                  ? `Projected output: ${projectedDims[0]} × ${projectedDims[1]} px`
                  : 'Originals remain untouched'}
              </p>
            </div>

            <MediaControlsPanel
              mediaType={studioKind}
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

            {c2paPromptPending && (
              <div className="notice-box warning">
                <strong>Confirm C2PA Invalidation</strong>
                <p style={{ margin: '6px 0' }}>
                  This media has signed C2PA Content Credentials. Proceeding will invalidate the
                  cryptographic signature on the exported copy.
                </p>
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => handleProcess(true)}
                >
                  Confirm &amp; Start Processing
                </button>
              </div>
            )}

            <div className="btn-row">
              <button
                type="button"
                className="btn btn-primary"
                style={{ flex: 1 }}
                disabled={!staged || submitting}
                onClick={() => handleProcess(false)}
              >
                <Play size={14} />
                {submitting ? 'Starting...' : 'Process Media'}
              </button>
              {activeJob && ['queued', 'running'].includes(activeJob.status) && (
                <button
                  type="button"
                  className="btn btn-danger"
                  onClick={async () => {
                    const updated = await api.cancelJob(activeJob.id);
                    setActiveJob(updated);
                    onRefreshGlobal();
                  }}
                >
                  <Square size={14} />
                  Cancel
                </button>
              )}
            </div>
          </div>

          {activeJob && (
            <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div className="card-header" style={{ marginBottom: 0 }}>
                <h3 className="card-title">Job Output &amp; Export</h3>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => onOpenLog(activeJob.id)}
                >
                  <Terminal size={13} />
                  Live Log
                </button>
              </div>

              <div className="progress-track">
                <div
                  className={`progress-fill ${
                    activeJob.status === 'completed'
                      ? 'done'
                      : activeJob.status === 'failed'
                        ? 'failed'
                        : activeJob.status === 'skipped' || activeJob.status === 'cancelled'
                          ? 'skipped'
                          : ''
                  }`}
                  style={{ width: `${activeJob.progress}%` }}
                />
              </div>

              <dl className="kv-list">
                <dt>Job ID</dt>
                <dd>{activeJob.id}</dd>
                <dt>Status</dt>
                <dd>{formatStatusLabel(activeJob.status)}</dd>
                <dt>Dimensions</dt>
                <dd>
                  {formatDimensions(activeJob.input_info)}
                  {activeJob.output_info?.width
                    ? ` → ${formatDimensions(activeJob.output_info)}`
                    : ''}
                </dd>
                <dt>File Size</dt>
                <dd>
                  {formatBytes(activeJob.size_bytes)}
                  {activeJob.output_size_bytes
                    ? ` → ${formatBytes(activeJob.output_size_bytes)}`
                    : ''}
                </dd>
                <dt>Duration</dt>
                <dd>{formatDurationMs(activeJob.duration_ms)}</dd>
                <dt>EXIF / XMP</dt>
                <dd>{activeJob.metadata_preserved ? 'Preserved' : 'Format-dependent'}</dd>
              </dl>

              {activeJob.error_message && (
                <div className="notice-box warning">{activeJob.error_message}</div>
              )}

              <div className="btn-row">
                {activeJob.has_output && (
                  <>
                    <a
                      className="btn btn-primary"
                      href={`/api/jobs/${encodeURIComponent(activeJob.id)}/output?download=1`}
                    >
                      <Download size={14} />
                      Export File
                    </a>
                    <button
                      type="button"
                      className="btn"
                      onClick={() => api.revealJob(activeJob.id)}
                    >
                      <FolderSearch size={14} />
                      Reveal
                    </button>
                  </>
                )}
                {(activeJob.status === 'failed' ||
                  activeJob.status === 'skipped' ||
                  activeJob.status === 'cancelled') && (
                  <button
                    type="button"
                    className="btn"
                    onClick={async () => {
                      const retried = await api.retryJob(activeJob.id);
                      setActiveJob(retried);
                      onOpenLog(retried.id);
                    }}
                  >
                    <RotateCcw size={14} />
                    Retry
                  </button>
                )}
                {activeJob.has_output && (
                  <button
                    type="button"
                    className="btn"
                    onClick={async () => {
                      const fresh = await api.enhanceJob(activeJob.id, {
                        edit: { ...edit, resolution: isImage ? '2k' : '1080p', clarity_preset: 'crisp' },
                        metadata,
                        privacy,
                        use_source: 'output',
                      });
                      setActiveJob(fresh);
                      onOpenLog(fresh.id);
                    }}
                  >
                    <Sparkles size={14} />
                    Quick Scale &amp; Crisp
                  </button>
                )}
              </div>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
