import { useRef, useState } from 'react';
import { Pause, Play, RotateCcw, SkipBack, SkipForward } from 'lucide-react';
import type { MediaInfo } from '../types';
import { formatBytes, formatDimensions } from '../utils/format';

interface VideoCompareProps {
  beforeUrl: string;
  afterUrl?: string | null;
  inputInfo?: MediaInfo;
  outputInfo?: MediaInfo;
  inputSizeBytes?: number;
  outputSizeBytes?: number | null;
}

export function VideoCompare({
  beforeUrl,
  afterUrl,
  inputInfo,
  outputInfo,
  inputSizeBytes,
  outputSizeBytes,
}: VideoCompareProps) {
  const inRef = useRef<HTMLVideoElement>(null);
  const outRef = useRef<HTMLVideoElement>(null);
  const [playing, setPlaying] = useState(false);

  const syncPlayToggle = () => {
    const v1 = inRef.current;
    const v2 = outRef.current;
    if (!v1 || !v2) return;
    if (v1.paused || v2.paused) {
      const t = Math.min(v1.currentTime || 0, v2.currentTime || 0);
      v1.muted = true;
      v1.currentTime = t;
      v2.currentTime = t;
      v1.play().catch(() => {});
      v2.play().catch(() => {});
      setPlaying(true);
    } else {
      v1.pause();
      v2.pause();
      setPlaying(false);
    }
  };

  const restartBoth = () => {
    const v1 = inRef.current;
    const v2 = outRef.current;
    if (!v1 || !v2) return;
    v1.muted = true;
    v1.currentTime = 0;
    v2.currentTime = 0;
    v1.play().catch(() => {});
    v2.play().catch(() => {});
    setPlaying(true);
  };

  const stepFrames = (deltaSec: number) => {
    const v1 = inRef.current;
    const v2 = outRef.current;
    if (v1) {
      v1.pause();
      v1.currentTime = Math.max(0, v1.currentTime + deltaSec);
    }
    if (v2) {
      v2.pause();
      v2.currentTime = Math.max(0, v2.currentTime + deltaSec);
    }
    setPlaying(false);
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      {afterUrl && (
        <div className="compare-toolbar" style={{ marginBottom: 0 }}>
          <div className="btn-row">
            <button type="button" className="btn btn-sm" onClick={syncPlayToggle}>
              {playing ? <Pause size={13} /> : <Play size={13} />}
              {playing ? 'Pause both' : 'Sync play both'}
            </button>
            <button type="button" className="btn btn-sm" onClick={restartBoth}>
              <RotateCcw size={13} />
              Restart both
            </button>
            <button type="button" className="btn btn-sm" onClick={() => stepFrames(-0.04)}>
              <SkipBack size={13} />
              -1f
            </button>
            <button type="button" className="btn btn-sm" onClick={() => stepFrames(0.04)}>
              <SkipForward size={13} />
              +1f
            </button>
          </div>
          <span className="pill mono">
            {formatDimensions(inputInfo)} → {formatDimensions(outputInfo)}
          </span>
        </div>
      )}

      <div className={afterUrl ? 'compare-side-grid' : ''}>
        <div className="compare-pane">
          <div className="compare-pane-head">
            Original · {formatDimensions(inputInfo)} · {inputInfo?.codec || '—'} ·{' '}
            {formatBytes(inputSizeBytes)}
          </div>
          <video
            ref={inRef}
            controls
            src={beforeUrl}
            preload="metadata"
            onPause={() => setPlaying(false)}
          />
        </div>

        {afterUrl && (
          <div className="compare-pane">
            <div className="compare-pane-head">
              Processed · {formatDimensions(outputInfo)} · {outputInfo?.codec || '—'} ·{' '}
              {formatBytes(outputSizeBytes)}
            </div>
            <video
              ref={outRef}
              controls
              src={afterUrl}
              preload="metadata"
              onPause={() => setPlaying(false)}
            />
          </div>
        )}
      </div>

      <div className="grid-2">
        <div className="notice-box">
          <strong>Input Stream</strong>
          <div className="mono" style={{ fontSize: 12, marginTop: 4 }}>
            {formatDimensions(inputInfo)} · {inputInfo?.fps ?? '—'} fps ·{' '}
            {inputInfo?.duration ? `${inputInfo.duration}s` : '—'} · Audio:{' '}
            {inputInfo?.has_audio ? inputInfo.audio_codec || 'present' : 'none'}
          </div>
        </div>
        {outputInfo?.width ? (
          <div className="notice-box">
            <strong>Output Stream</strong>
            <div className="mono" style={{ fontSize: 12, marginTop: 4 }}>
              {formatDimensions(outputInfo)} · {outputInfo?.fps ?? '—'} fps ·{' '}
              {outputInfo?.duration ? `${outputInfo.duration}s` : '—'} · Audio:{' '}
              {outputInfo?.has_audio ? outputInfo.audio_codec || 'preserved' : 'muted'}
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
