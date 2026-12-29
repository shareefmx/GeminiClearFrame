import { useRef, useState } from 'react';
import { Card } from '../components/Card';
import { Dropzone } from '../components/Dropzone';
import { LogTerminal } from '../components/LogTerminal';
import { VerdictBadge } from '../components/VerdictBadge';
import { useInspectionJob } from '../features/inspect/useInspectionJob';
import type { SampledFrame } from '../lib/schemas';

export function VideoAnalyzerPage() {
  const {
    activeJobId,
    job,
    uploading,
    uploadError,
    events,
    connState,
    uploadSingle,
  } = useInspectionJob('video_analyze');

  const videoRef = useRef<HTMLVideoElement>(null);
  const [selectedFrame, setSelectedFrame] = useState<SampledFrame | null>(null);

  const tech = job?.technical ?? {};
  const frames = job?.frames ?? [];
  const activeFrame = selectedFrame ?? frames[0] ?? null;

  const seekToFrame = (frame: SampledFrame) => {
    setSelectedFrame(frame);
    if (videoRef.current) {
      videoRef.current.currentTime = frame.timestamp_sec;
    }
  };

  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">Video Analyzer</h1>
          <p className="page-description">
            FFprobe stream inspection, 12-frame Veo/Gemini read-only probing, and interactive frame timeline.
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
        <Card title="Video Upload" subtitle="MP4, MOV, MKV, WEBM, AVI (≤ 500 MB)">
          <div style={{ display: 'grid', gap: 12 }}>
            <Dropzone
              accept=".mp4,.mov,.mkv,.webm,.avi,video/*"
              subtitle="Drop MP4, MOV, MKV, WEBM, or AVI video"
              onFileSelected={(f) => {
                setSelectedFrame(null);
                void uploadSingle(f);
              }}
              disabled={uploading}
            />
            {uploadError && (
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
                {uploadError}
              </div>
            )}
          </div>
        </Card>

        <Card
          title="Video Player & Timeline"
          subtitle={job ? job.filename : 'Upload a video to inspect streams and frames'}
          actions={job?.verdict ? <VerdictBadge verdict={job.verdict} /> : undefined}
        >
          {!job ? (
            <div
              style={{
                minHeight: 220,
                display: 'grid',
                placeItems: 'center',
                background: 'var(--surface-soft)',
                borderRadius: 10,
                color: 'var(--muted)',
              }}
            >
              Video playback and sampled frame timeline appear here.
            </div>
          ) : (
            <div style={{ display: 'grid', gap: 14 }}>
              <video
                ref={videoRef}
                src={`/api/jobs/${encodeURIComponent(job.id)}/media`}
                controls
                style={{ width: '100%', maxHeight: 300, borderRadius: 10, background: '#0b0f19' }}
              />

              {activeFrame && (
                <div style={{ display: 'grid', gap: 8 }}>
                  <div style={{ fontSize: 12.5, fontWeight: 600 }}>
                    Inspected Frame #{activeFrame.index + 1} @ {activeFrame.timestamp_sec}s
                    {activeFrame.detected
                      ? ` — ${activeFrame.kind} (score ${activeFrame.confidence.toFixed(2)})`
                      : ' — no corner watermark matched'}
                  </div>
                  <div
                    style={{
                      position: 'relative',
                      borderRadius: 8,
                      overflow: 'hidden',
                      border: '1px solid var(--border)',
                      background: '#0b0f19',
                    }}
                  >
                    <img
                      src={`/api/jobs/${encodeURIComponent(job.id)}/frames/${encodeURIComponent(activeFrame.filename)}`}
                      alt={`Sampled frame at ${activeFrame.timestamp_sec}s`}
                      style={{ width: '100%', maxHeight: 220, objectFit: 'contain', display: 'block' }}
                    />
                    {activeFrame.box && activeFrame.box.image_width > 0 && activeFrame.box.image_height > 0 && (
                      <div
                        style={{
                          position: 'absolute',
                          left: `${(activeFrame.box.x / activeFrame.box.image_width) * 100}%`,
                          top: `${(activeFrame.box.y / activeFrame.box.image_height) * 100}%`,
                          width: `${(activeFrame.box.width / activeFrame.box.image_width) * 100}%`,
                          height: `${(activeFrame.box.height / activeFrame.box.image_height) * 100}%`,
                          border: '2px solid #f59e0b',
                          borderRadius: 4,
                          pointerEvents: 'none',
                        }}
                      />
                    )}
                  </div>
                </div>
              )}

              {frames.length > 0 && (
                <div style={{ display: 'grid', gap: 6 }}>
                  <strong style={{ fontSize: 12.5 }}>Sampled Timeline ({frames.length} frames)</strong>
                  <div style={{ display: 'flex', gap: 8, overflowX: 'auto', paddingBottom: 6 }}>
                    {frames.map((frame) => {
                      const active = activeFrame?.index === frame.index;
                      return (
                        <button
                          key={frame.index}
                          type="button"
                          onClick={() => seekToFrame(frame)}
                          style={{
                            border: `2px solid ${
                              active
                                ? 'var(--accent)'
                                : frame.detected
                                  ? 'var(--warning)'
                                  : 'var(--border)'
                            }`,
                            borderRadius: 8,
                            padding: 3,
                            background: 'var(--surface)',
                            color: 'var(--text)',
                            cursor: 'pointer',
                            flexShrink: 0,
                            textAlign: 'center',
                          }}
                        >
                          <img
                            src={`/api/jobs/${encodeURIComponent(job.id)}/frames/${encodeURIComponent(frame.filename)}`}
                            alt={`Timeline frame ${frame.index + 1}`}
                            style={{ width: 72, height: 48, objectFit: 'cover', borderRadius: 4, display: 'block' }}
                          />
                          <span className="mono" style={{ fontSize: 11 }}>
                            {frame.timestamp_sec}s
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          )}
        </Card>

        <Card title="Stream & Watermark Details" subtitle="Extracted via FFprobe & Veo 12-frame probe">
          {!job ? (
            <p style={{ margin: 0, color: 'var(--muted)' }}>No video metadata loaded.</p>
          ) : (
            <dl style={{ margin: 0, display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '6px 12px', fontSize: 12.5 }}>
              <dt style={{ color: 'var(--muted)' }}>Container</dt>
              <dd style={{ margin: 0 }} className="mono">{String(tech.container_format ?? job.mime)}</dd>
              <dt style={{ color: 'var(--muted)' }}>Duration</dt>
              <dd style={{ margin: 0 }} className="mono">{tech.duration_sec != null ? `${String(tech.duration_sec)} s` : '—'}</dd>
              <dt style={{ color: 'var(--muted)' }}>Resolution</dt>
              <dd style={{ margin: 0 }} className="mono">{String(tech.width ?? '—')} × {String(tech.height ?? '—')}</dd>
              <dt style={{ color: 'var(--muted)' }}>FPS / Frames</dt>
              <dd style={{ margin: 0 }} className="mono">{String(tech.fps ?? '—')} fps · {String(tech.frame_count ?? '—')}</dd>
              <dt style={{ color: 'var(--muted)' }}>Video Codec</dt>
              <dd style={{ margin: 0 }} className="mono">{String(tech.video_codec ?? '—')} ({String(tech.video_streams ?? 0)} stream)</dd>
              <dt style={{ color: 'var(--muted)' }}>Audio Codec</dt>
              <dd style={{ margin: 0 }} className="mono">{String(tech.audio_codec ?? 'none')} ({String(tech.audio_streams ?? 0)} stream)</dd>
              <dt style={{ color: 'var(--muted)' }}>Bitrate</dt>
              <dd style={{ margin: 0 }} className="mono">{tech.bitrate ? `${Math.round(Number(tech.bitrate) / 1000)} kbps` : '—'}</dd>
              <dt style={{ color: 'var(--muted)' }}>Created</dt>
              <dd style={{ margin: 0 }} className="mono">{String(tech.creation_timestamp ?? '—')}</dd>
              <dt style={{ color: 'var(--muted)' }}>Watermark</dt>
              <dd style={{ margin: 0 }} className="mono">
                {job.watermark?.detected
                  ? `${job.watermark.kind} (${job.watermark.confidence.toFixed(2)})`
                  : `None across ${frames.length} sampled frame(s)`}
              </dd>
            </dl>
          )}
        </Card>
      </div>
    </>
  );
}
