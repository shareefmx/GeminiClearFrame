import {
  Eye,
  EyeOff,
  Maximize2,
  RotateCcw,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { useRef, useState } from 'react';
import { Button } from '../components/Button';
import { Card } from '../components/Card';
import { Dropzone } from '../components/Dropzone';
import { LogTerminal } from '../components/LogTerminal';
import { VerdictBadge } from '../components/VerdictBadge';
import { useInspectionJob } from '../features/inspect/useInspectionJob';
import { ApiClientError, uploadMedia } from '../lib/api';

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function ImageAnalyzerPage() {
  const {
    activeJobId,
    job,
    uploading,
    uploadError,
    events,
    connState,
    selectJob,
    uploadSingle,
  } = useInspectionJob('image_analyze');

  const [recentUploads, setRecentUploads] = useState<{ id: string; name: string }[]>([]);
  const [multiError, setMultiError] = useState<string | null>(null);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [showOverlay, setShowOverlay] = useState(true);
  const [showOriginalOnly, setShowOriginalOnly] = useState(false);
  const viewerRef = useRef<HTMLDivElement>(null);

  const handleMultiple = async (files: File[]) => {
    setMultiError(null);
    const created: { id: string; name: string }[] = [];
    for (const file of files) {
      try {
        const { jobId } = await uploadMedia(file, 'image_analyze');
        created.push({ id: jobId, name: file.name });
      } catch (err) {
        setMultiError(
          err instanceof ApiClientError ? `${file.name}: ${err.message}` : `${file.name}: upload failed`,
        );
      }
    }
    if (created.length > 0) {
      setRecentUploads((prev) => [...created, ...prev].slice(0, 10));
      selectJob(created[0]!.id);
    }
  };

  const resetView = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  const toggleFullscreen = async () => {
    if (!viewerRef.current) return;
    if (document.fullscreenElement) {
      await document.exitFullscreen();
    } else if (viewerRef.current.requestFullscreen) {
      await viewerRef.current.requestFullscreen();
    }
  };

  const wm = job?.watermark;
  const box = wm?.detected ? wm.box : null;
  const tech = job?.technical ?? {};
  const isImage = !job || job.mime.startsWith('image/');

  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">Image Analyzer</h1>
          <p className="page-description">
            Read-only 3-stage NCC watermark recognition (Gemini V1/V2 &amp; Veo), technical inspection, and zoomable preview.
          </p>
        </div>
      </div>

      {activeJobId && (
        <LogTerminal
          events={events}
          connectionState={connState}
          jobFilename={job?.filename ?? activeJobId}
        />
      )}

      <div className="three-col-grid">
        <Card title="Image Upload" subtitle="JPG, PNG, WebP, TIFF, BMP (≤ 25 MB)">
          <div style={{ display: 'grid', gap: 12 }}>
            <Dropzone
              multiple
              accept=".jpg,.jpeg,.png,.webp,.tiff,.tif,.bmp,.heic"
              subtitle="Drop one or multiple images (JPG, PNG, WebP, TIFF, BMP)"
              onFileSelected={(f) => void uploadSingle(f)}
              onMultipleSelected={(fs) => void handleMultiple(fs)}
              disabled={uploading}
            />
            {(uploadError || multiError) && (
              <div
                role="alert"
                style={{
                  padding: '10px 12px',
                  borderRadius: 9,
                  background: 'var(--danger-soft)',
                  color: 'var(--danger)',
                  fontSize: 12.5,
                }}
              >
                {uploadError ?? multiError}
              </div>
            )}
            {recentUploads.length > 0 && (
              <div style={{ display: 'grid', gap: 6 }}>
                <strong style={{ fontSize: 12.5 }}>Session Queue</strong>
                {recentUploads.map((item) => (
                  <Button
                    key={item.id}
                    variant={item.id === activeJobId ? 'primary' : 'default'}
                    onClick={() => selectJob(item.id)}
                  >
                    {item.name}
                  </Button>
                ))}
              </div>
            )}
          </div>
        </Card>

        <Card
          title="Interactive Preview"
          subtitle={job ? job.filename : 'Upload an image to inspect'}
          actions={job?.verdict ? <VerdictBadge verdict={job.verdict} /> : undefined}
        >
          {!job ? (
            <div
              style={{
                minHeight: 240,
                display: 'grid',
                placeItems: 'center',
                background: 'var(--surface-soft)',
                borderRadius: 10,
                color: 'var(--muted)',
              }}
            >
              Zoom, pan, fullscreen, and read-only watermark overlays appear here.
            </div>
          ) : !isImage ? (
            <div className="honest-notice">
              This job is a video ({job.mime}). Open it in Video Analyzer for timeline inspection.
            </div>
          ) : (
            <div style={{ display: 'grid', gap: 12 }}>
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                <Button onClick={() => setZoom((z) => Math.min(4, Number((z + 0.5).toFixed(1))))} aria-label="Zoom in">
                  <ZoomIn size={14} aria-hidden="true" />
                </Button>
                <Button onClick={() => setZoom((z) => Math.max(1, Number((z - 0.5).toFixed(1))))} aria-label="Zoom out">
                  <ZoomOut size={14} aria-hidden="true" />
                </Button>
                <Button onClick={() => setPan((p) => ({ x: p.x - 24, y: p.y }))}>Pan ←</Button>
                <Button onClick={() => setPan((p) => ({ x: p.x + 24, y: p.y }))}>Pan →</Button>
                <Button onClick={resetView} aria-label="Reset zoom and pan">
                  <RotateCcw size={14} aria-hidden="true" />
                  <span>{zoom}x</span>
                </Button>
                <Button onClick={() => void toggleFullscreen()} aria-label="Toggle fullscreen">
                  <Maximize2 size={14} aria-hidden="true" />
                </Button>
                {box && (
                  <Button onClick={() => setShowOriginalOnly((v) => !v)}>
                    {showOriginalOnly ? 'Show overlays' : 'Original only'}
                  </Button>
                )}
              </div>

              <div
                ref={viewerRef}
                style={{
                  position: 'relative',
                  overflow: 'hidden',
                  borderRadius: 10,
                  border: '1px solid var(--border)',
                  background: '#0b0f19',
                  minHeight: 240,
                  display: 'grid',
                  placeItems: 'center',
                }}
              >
                <div
                  style={{
                    position: 'relative',
                    transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
                    transformOrigin: 'center center',
                    transition: 'transform 120ms ease',
                  }}
                >
                  <img
                    src={`/api/jobs/${encodeURIComponent(job.id)}/media`}
                    alt={`Analyzed image ${job.filename}`}
                    style={{ maxWidth: '100%', maxHeight: 360, display: 'block' }}
                  />
                  {box && showOverlay && !showOriginalOnly && box.image_width > 0 && box.image_height > 0 && (
                    <div
                      data-testid="watermark-highlight-box"
                      style={{
                        position: 'absolute',
                        left: `${(box.x / box.image_width) * 100}%`,
                        top: `${(box.y / box.image_height) * 100}%`,
                        width: `${(box.width / box.image_width) * 100}%`,
                        height: `${(box.height / box.image_height) * 100}%`,
                        border: '2px solid #f59e0b',
                        boxShadow: '0 0 0 2px rgba(11, 15, 25, 0.75)',
                        borderRadius: 4,
                        pointerEvents: 'none',
                      }}
                    />
                  )}
                </div>
              </div>

              {box && (
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                  <span style={{ fontSize: 12.5, color: 'var(--warning)' }}>
                    Read-only watermark region highlighted (pixels untouched).
                  </span>
                  <Button onClick={() => setShowOverlay((v) => !v)}>
                    {showOverlay ? <EyeOff size={14} aria-hidden="true" /> : <Eye size={14} aria-hidden="true" />}
                    <span>{showOverlay ? 'Hide box' : 'Show box'}</span>
                  </Button>
                </div>
              )}
            </div>
          )}
        </Card>

        <div style={{ display: 'grid', gap: 16 }}>
          <Card title="Watermark Analysis" subtitle="GeminiWatermarkTool-compatible read-only 3-stage NCC">
            {!job ? (
              <p style={{ margin: 0, color: 'var(--muted)' }}>Awaiting image analysis.</p>
            ) : (
              <dl style={{ margin: 0, display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '6px 12px', fontSize: 12.5 }}>
                <dt style={{ color: 'var(--muted)' }}>Detected</dt>
                <dd style={{ margin: 0 }} className="mono">{String(Boolean(wm?.detected))}</dd>
                <dt style={{ color: 'var(--muted)' }}>Type / Profile</dt>
                <dd style={{ margin: 0 }} className="mono">{wm?.kind ?? 'none'} {wm?.variant ? `(${wm.variant})` : ''}</dd>
                <dt style={{ color: 'var(--muted)' }}>3-Stage NCC</dt>
                <dd style={{ margin: 0 }} className="mono">
                  conf {(wm?.confidence ?? 0).toFixed(3)} · spatial {(wm?.spatial_score ?? 0).toFixed(2)} · grad {(wm?.gradient_score ?? 0).toFixed(2)} · var {(wm?.variance_score ?? 0).toFixed(2)}
                </dd>
                <dt style={{ color: 'var(--muted)' }}>Region &amp; Box</dt>
                <dd style={{ margin: 0 }} className="mono">
                  {box ? `${wm?.region} (${box.x}, ${box.y}, ${box.width}×${box.height})` : 'none'}
                </dd>
                <dt style={{ color: 'var(--muted)' }}>Method</dt>
                <dd style={{ margin: 0 }} className="mono">{wm?.method ?? 'three_stage_ncc_read_only'}</dd>
                <dt style={{ color: 'var(--muted)' }}>Duration</dt>
                <dd style={{ margin: 0 }} className="mono">{wm?.duration_ms ?? 0} ms</dd>
              </dl>
            )}
          </Card>

          <Card title="Technical Properties" subtitle="Decoded from image stream & container">
            {!job ? (
              <p style={{ margin: 0, color: 'var(--muted)' }}>No image properties loaded.</p>
            ) : (
              <dl style={{ margin: 0, display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '6px 12px', fontSize: 12.5 }}>
                <dt style={{ color: 'var(--muted)' }}>Dimensions</dt>
                <dd style={{ margin: 0 }} className="mono">
                  {String(tech.width ?? '—')} × {String(tech.height ?? '—')} ({String(tech.aspect_ratio ?? '—')})
                </dd>
                <dt style={{ color: 'var(--muted)' }}>Color / Depth</dt>
                <dd style={{ margin: 0 }} className="mono">
                  {String(tech.color_space ?? '—')} · {String(tech.bit_depth ?? '—')}-bit
                </dd>
                <dt style={{ color: 'var(--muted)' }}>Format / Comp</dt>
                <dd style={{ margin: 0 }} className="mono">
                  {String(tech.format ?? job.mime)} · {String(tech.compression ?? '—')}
                </dd>
                <dt style={{ color: 'var(--muted)' }}>ICC Profile</dt>
                <dd style={{ margin: 0 }} className="mono">
                  {tech.has_icc_profile ? `Embedded (${String(tech.icc_profile_bytes ?? 0)} B)` : 'None'}
                </dd>
                <dt style={{ color: 'var(--muted)' }}>File Size</dt>
                <dd style={{ margin: 0 }} className="mono">{formatBytes(job.size)}</dd>
                <dt style={{ color: 'var(--muted)' }}>SHA-256</dt>
                <dd style={{ margin: 0, wordBreak: 'break-all' }} className="mono">{job.sha256}</dd>
              </dl>
            )}
          </Card>
        </div>
      </div>
    </>
  );
}
