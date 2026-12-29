import { Eye, EyeOff } from 'lucide-react';
import { useState } from 'react';
import type { JobDetail } from '../lib/schemas';
import { Button } from './Button';
import { Card } from './Card';
import { VerdictBadge } from './VerdictBadge';

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function Preview({ job }: { job: JobDetail | null }) {
  const [showWatermarkBox, setShowWatermarkBox] = useState(true);

  if (!job) {
    return (
      <Card title="Preview & Verdict" subtitle="Select a file to begin inspection">
        <div
          style={{
            minHeight: 220,
            display: 'grid',
            placeItems: 'center',
            background: 'var(--surface-soft)',
            borderRadius: 10,
            color: 'var(--muted)',
            padding: 20,
            textAlign: 'center',
          }}
        >
          Media preview, verdict badge, and watermark highlight overlay will appear here.
        </div>
      </Card>
    );
  }

  const isVideo = job.mime.startsWith('video/');
  const mediaUrl = `/api/jobs/${encodeURIComponent(job.id)}/media`;
  const wm = job.watermark;
  const box = wm?.detected ? wm.box : null;

  return (
    <Card
      title="Preview & Verdict"
      subtitle={job.filename}
      actions={job.verdict ? <VerdictBadge verdict={job.verdict} /> : undefined}
    >
      <div style={{ display: 'grid', gap: 14 }}>
        <div
          style={{
            position: 'relative',
            borderRadius: 10,
            overflow: 'hidden',
            border: '1px solid var(--border)',
            background: '#0b1120',
            display: 'grid',
            placeItems: 'center',
          }}
        >
          {isVideo ? (
            <video
              src={mediaUrl}
              controls
              style={{ width: '100%', maxHeight: 340, display: 'block' }}
            />
          ) : (
            <div style={{ position: 'relative', display: 'inline-block', width: '100%' }}>
              <img
                src={mediaUrl}
                alt={`Preview of ${job.filename}`}
                style={{ width: '100%', maxHeight: 340, objectFit: 'contain', display: 'block' }}
              />
              {box && showWatermarkBox && box.image_width > 0 && box.image_height > 0 && (
                <div
                  data-testid="watermark-highlight-box"
                  aria-label="Detected visible watermark region"
                  style={{
                    position: 'absolute',
                    left: `${(box.x / box.image_width) * 100}%`,
                    top: `${(box.y / box.image_height) * 100}%`,
                    width: `${(box.width / box.image_width) * 100}%`,
                    height: `${(box.height / box.image_height) * 100}%`,
                    border: '2px solid #fbbf24',
                    boxShadow: '0 0 0 2px rgba(9, 14, 26, 0.7)',
                    borderRadius: 4,
                    pointerEvents: 'none',
                  }}
                />
              )}
            </div>
          )}
        </div>

        {wm?.detected && (
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 10,
              flexWrap: 'wrap',
              padding: '8px 12px',
              borderRadius: 9,
              background: 'var(--warning-soft)',
              border: '1px solid color-mix(in srgb, var(--warning) 35%, transparent)',
              fontSize: 12.5,
            }}
          >
            <div>
              <strong>Visible watermark ({wm.kind}):</strong> template match score{' '}
              <span className="mono">{(wm.confidence * 100).toFixed(1)}%</span>
              <div style={{ color: 'var(--muted)', fontSize: 11.5 }}>
                Unsigned visual indication only — match score is not an AI probability.
              </div>
            </div>
            {!isVideo && box && (
              <Button
                onClick={() => setShowWatermarkBox((prev) => !prev)}
                aria-pressed={showWatermarkBox}
              >
                {showWatermarkBox ? (
                  <>
                    <EyeOff size={14} aria-hidden="true" />
                    <span>Hide box</span>
                  </>
                ) : (
                  <>
                    <Eye size={14} aria-hidden="true" />
                    <span>Show box</span>
                  </>
                )}
              </Button>
            )}
          </div>
        )}

        {job.explanation && (
          <div className="honest-notice">{job.explanation}</div>
        )}

        {job.verdict === 'no_markers_found' && (
          <div style={{ fontSize: 12, color: 'var(--muted)' }}>
            Missing metadata or missing visible watermarks never prove human creation.
          </div>
        )}

        <dl
          style={{
            margin: 0,
            display: 'grid',
            gridTemplateColumns: 'auto 1fr',
            gap: '6px 12px',
            fontSize: 12.5,
          }}
        >
          <dt style={{ color: 'var(--muted)' }}>MIME type</dt>
          <dd style={{ margin: 0 }} className="mono">{job.mime}</dd>
          <dt style={{ color: 'var(--muted)' }}>Size</dt>
          <dd style={{ margin: 0 }} className="mono">{formatBytes(job.size)}</dd>
          <dt style={{ color: 'var(--muted)' }}>SHA-256</dt>
          <dd style={{ margin: 0, wordBreak: 'break-all' }} className="mono">{job.sha256}</dd>
        </dl>
      </div>
    </Card>
  );
}
