import { useState } from 'react';
import { Eye, Maximize2, Move, RotateCcw, SlidersHorizontal, ZoomIn, ZoomOut } from 'lucide-react';
import type { MediaInfo } from '../types';
import { formatDimensions } from '../utils/format';

interface ImageCompareProps {
  beforeUrl: string;
  afterUrl?: string | null;
  inputInfo?: MediaInfo;
  outputInfo?: MediaInfo;
  watermarkRegion?: [number, number, number, number] | null;
  previewFilterCss?: string;
}

export function ImageCompare({
  beforeUrl,
  afterUrl,
  inputInfo,
  outputInfo,
  watermarkRegion,
  previewFilterCss,
}: ImageCompareProps) {
  const [viewMode, setViewMode] = useState<'slider' | 'side'>('slider');
  const [sliderPct, setSliderPct] = useState(50);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const [dragOrigin, setDragOrigin] = useState({ x: 0, y: 0 });
  const [showRegion, setShowRegion] = useState(Boolean(watermarkRegion));

  const imgW = inputInfo?.width || 0;
  const imgH = inputInfo?.height || 0;

  const regionStyle =
    showRegion && watermarkRegion && imgW > 0 && imgH > 0
      ? {
          left: `${(watermarkRegion[0] / imgW) * 100}%`,
          top: `${(watermarkRegion[1] / imgH) * 100}%`,
          width: `${(watermarkRegion[2] / imgW) * 100}%`,
          height: `${(watermarkRegion[3] / imgH) * 100}%`,
        }
      : null;

  const transformStyle = {
    transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
    cursor: zoom > 1 ? (dragging ? 'grabbing' : 'grab') : 'default',
  };

  return (
    <div>
      <div className="compare-toolbar">
        <div className="pill-group">
          {afterUrl && (
            <>
              <button
                type="button"
                className={`seg-pill ${viewMode === 'slider' ? 'active' : ''}`}
                onClick={() => setViewMode('slider')}
              >
                <SlidersHorizontal size={12} style={{ marginRight: 4, verticalAlign: 'middle' }} />
                Slider
              </button>
              <button
                type="button"
                className={`seg-pill ${viewMode === 'side' ? 'active' : ''}`}
                onClick={() => setViewMode('side')}
              >
                Side by side
              </button>
            </>
          )}
          {watermarkRegion && (
            <button
              type="button"
              className={`seg-pill ${showRegion ? 'active' : ''}`}
              onClick={() => setShowRegion((v) => !v)}
              title="Toggle detected watermark region overlay"
            >
              <Eye size={12} style={{ marginRight: 4, verticalAlign: 'middle' }} />
              Watermark box
            </button>
          )}
        </div>

        <div className="btn-row">
          <span className="pill mono">
            {formatDimensions(inputInfo)}
            {outputInfo?.width ? ` → ${formatDimensions(outputInfo)}` : ''}
          </span>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
            aria-label="Zoom out"
          >
            <ZoomOut size={14} />
          </button>
          <span className="mono" style={{ fontSize: 12, minWidth: 44, textAlign: 'center' }}>
            {Math.round(zoom * 100)}%
          </span>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => setZoom((z) => Math.min(4, Number((z + 0.25).toFixed(2))))}
            aria-label="Zoom in"
          >
            <ZoomIn size={14} />
          </button>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => setZoom(2)}
            title="Inspect 200% zoom"
          >
            <Maximize2 size={13} />
            2x
          </button>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => {
              setZoom(1);
              setPan({ x: 0, y: 0 });
            }}
            title="Reset zoom and pan"
          >
            <RotateCcw size={13} />
            Reset
          </button>
        </div>
      </div>

      {afterUrl && viewMode === 'side' ? (
        <div className="compare-side-grid">
          <div className="compare-pane">
            <div className="compare-pane-head">Before · Original ({formatDimensions(inputInfo)})</div>
            <div style={{ position: 'relative', overflow: 'hidden' }}>
              <img src={beforeUrl} alt="Original input" style={transformStyle} />
              {regionStyle && <div className="watermark-region-box" style={regionStyle} />}
            </div>
          </div>
          <div className="compare-pane">
            <div className="compare-pane-head">
              After · Processed ({formatDimensions(outputInfo)})
            </div>
            <div style={{ position: 'relative', overflow: 'hidden' }}>
              <img src={afterUrl} alt="Processed output" style={transformStyle} />
            </div>
          </div>
        </div>
      ) : (
        <>
          <div
            className="compare-viewport"
            onPointerDown={(e) => {
              if (zoom <= 1) return;
              setDragging(true);
              setDragOrigin({ x: e.clientX - pan.x, y: e.clientY - pan.y });
            }}
            onPointerMove={(e) => {
              if (!dragging) return;
              setPan({ x: e.clientX - dragOrigin.x, y: e.clientY - dragOrigin.y });
            }}
            onPointerUp={() => setDragging(false)}
            onPointerLeave={() => setDragging(false)}
          >
            <div className="compare-canvas-wrap" style={transformStyle}>
              {afterUrl ? (
                <>
                  <span className="compare-tag before">Before</span>
                  <span className="compare-tag after">After</span>
                  <img src={afterUrl} alt="Processed output" />
                  <div
                    className="compare-before-overlay"
                    style={{ clipPath: `inset(0 ${100 - sliderPct}% 0 0)` }}
                  >
                    <img src={beforeUrl} alt="Original input" />
                  </div>
                  <div className="compare-divider" style={{ left: `${sliderPct}%` }}>
                    <div className="compare-handle">
                      <Move size={13} />
                    </div>
                  </div>
                </>
              ) : (
                <img
                  src={beforeUrl}
                  alt="Staged input preview"
                  style={previewFilterCss ? { filter: previewFilterCss } : undefined}
                />
              )}
              {regionStyle && <div className="watermark-region-box" style={regionStyle} />}
            </div>
          </div>

          {afterUrl && (
            <div style={{ marginTop: 10 }}>
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  fontSize: 12,
                  marginBottom: 4,
                }}
                className="muted"
              >
                <span>Before (Original)</span>
                <span>Drag slider to compare</span>
                <span>After (Processed)</span>
              </div>
              <input
                type="range"
                min={0}
                max={100}
                value={sliderPct}
                onChange={(e) => setSliderPct(Number(e.target.value))}
                className="range-input"
                aria-label="Before and after comparison slider"
              />
            </div>
          )}
        </>
      )}
    </div>
  );
}
