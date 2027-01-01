import { useState } from 'react';
import { ChevronDown, ChevronRight, Info } from 'lucide-react';
import type {
  EditOptionsState,
  JobMode,
  MediaType,
  MetadataFieldsState,
  PrivacyOptionsState,
} from '../types';

export const DEFAULT_EDIT_STATE: EditOptionsState = {
  resolution: 'original',
  clarity_preset: 'off',
  clarity: 0,
  sharpness: 1,
  contrast: 1,
  brightness: 1,
  saturation: 1,
  exposure: 0,
  denoise: 'off',
  auto_tone: false,
  aspect_ratio: 'original',
  crop_x: null,
  crop_y: null,
  crop_w: null,
  crop_h: null,
  rotate: 0,
  flip_h: false,
  flip_v: false,
  trim_start: null,
  trim_end: null,
  speed: 1,
  output_format: 'original',
  video_codec: 'auto',
  preserve_audio: true,
  image_quality: 94,
  video_crf: 18,
  video_preset: 'medium',
};

export const DEFAULT_METADATA_STATE: MetadataFieldsState = {
  title: '',
  author: '',
  copyright: '',
  comment: '',
};

export const DEFAULT_PRIVACY_STATE: PrivacyOptionsState = {
  strip_gps: false,
  strip_device_ids: false,
  strip_camera_details: false,
  strip_personal: false,
  strip_location: false,
  strip_c2pa: false,
  confirm_c2pa_invalidation: false,
};

const CLARITY_PRESETS: Record<string, Partial<EditOptionsState>> = {
  off: {
    clarity: 0,
    sharpness: 1,
    contrast: 1,
    brightness: 1,
    saturation: 1,
    exposure: 0,
    denoise: 'off',
    auto_tone: false,
  },
  natural: {
    clarity: 0.45,
    sharpness: 1.18,
    contrast: 1.06,
    brightness: 1,
    saturation: 1.04,
    denoise: 'light',
    auto_tone: false,
  },
  crisp: {
    clarity: 0.85,
    sharpness: 1.35,
    contrast: 1.12,
    brightness: 1.02,
    saturation: 1.08,
    denoise: 'light',
    auto_tone: true,
  },
  ultra: {
    clarity: 1.25,
    sharpness: 1.55,
    contrast: 1.18,
    brightness: 1.03,
    saturation: 1.12,
    denoise: 'medium',
    auto_tone: true,
  },
  vivid: {
    clarity: 0.95,
    sharpness: 1.32,
    contrast: 1.16,
    brightness: 1.02,
    saturation: 1.24,
    denoise: 'light',
    auto_tone: true,
  },
};

export interface WatermarkEngineConfig {
  // image
  denoise: string;
  sigma: number;
  strength: number;
  threshold: number;
  force: boolean;
  legacy: boolean;
  no_legacy: boolean;
  force_small: boolean;
  force_large: boolean;
  region: string;
  snap: boolean;
  restoration_method: string;
  // video
  mark: string;
  variant: string;
  auto_fallback: boolean;
  ml: boolean;
  cpu: boolean;
  veo_alpha: string;
}

export const DEFAULT_WM_CONFIG: WatermarkEngineConfig = {
  denoise: 'off',
  sigma: 50,
  strength: 120,
  threshold: 0.25,
  force: false,
  legacy: false,
  no_legacy: false,
  force_small: false,
  force_large: false,
  region: '',
  snap: false,
  restoration_method: 'auto',
  mark: 'auto',
  variant: 'auto',
  auto_fallback: true,
  ml: false,
  cpu: false,
  veo_alpha: '',
};

interface MediaControlsPanelProps {
  mediaType: MediaType;
  mode: JobMode;
  onModeChange: (m: JobMode) => void;
  lockEditOnly?: boolean;
  edit: EditOptionsState;
  onEditChange: (patch: Partial<EditOptionsState>) => void;
  wm: WatermarkEngineConfig;
  onWmChange: (patch: Partial<WatermarkEngineConfig>) => void;
  metadata: MetadataFieldsState;
  onMetadataChange: (patch: Partial<MetadataFieldsState>) => void;
  privacy: PrivacyOptionsState;
  onPrivacyChange: (patch: Partial<PrivacyOptionsState>) => void;
}

function Accordion({
  title,
  defaultOpen = false,
  children,
}: {
  title: string;
  defaultOpen?: boolean;
  children: React.ReactNode;
}) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="accordion">
      <button
        type="button"
        className="accordion-summary"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
      >
        <span>{title}</span>
        {open ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
      </button>
      {open && <div className="accordion-body">{children}</div>}
    </div>
  );
}

export function MediaControlsPanel({
  mediaType,
  mode,
  onModeChange,
  lockEditOnly = false,
  edit,
  onEditChange,
  wm,
  onWmChange,
  metadata,
  onMetadataChange,
  privacy,
  onPrivacyChange,
}: MediaControlsPanelProps) {
  const isImage = mediaType === 'image';
  const resChoices = isImage
    ? [
        ['original', 'Original'],
        ['480p', '480p'],
        ['720p', '720p'],
        ['1080p', '1080p'],
        ['2160p', '2160p / 4K'],
        ['1k', '1K long'],
        ['2k', '2K long'],
        ['4k', '4K long'],
      ]
    : [
        ['original', 'Original'],
        ['480p', '480p'],
        ['720p', '720p'],
        ['1080p', '1080p'],
        ['2160p', '2160p / 4K'],
      ];

  const showEditControls = mode === 'edit' || mode === 'watermark_and_edit';

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      {!lockEditOnly && (
        <div className="mode-tabs" role="tablist">
          <button
            type="button"
            className={`mode-tab ${mode === 'watermark' ? 'active' : ''}`}
            onClick={() => onModeChange('watermark')}
          >
            Watermark
          </button>
          <button
            type="button"
            className={`mode-tab ${mode === 'watermark_and_edit' ? 'active' : ''}`}
            onClick={() => onModeChange('watermark_and_edit')}
          >
            Clean + Enhance
          </button>
          <button
            type="button"
            className={`mode-tab ${mode === 'edit' ? 'active' : ''}`}
            onClick={() => onModeChange('edit')}
          >
            Enhance Only
          </button>
        </div>
      )}

      {showEditControls && (
        <Accordion title="Output Resolution & Format" defaultOpen>
          <div className="field">
            <span className="field-label">Target Resolution Preset</span>
            <div className="pill-group">
              {resChoices.map(([val, label]) => (
                <button
                  key={val}
                  type="button"
                  className={`seg-pill ${edit.resolution === val ? 'active' : ''}`}
                  onClick={() =>
                    onEditChange({ resolution: val as EditOptionsState['resolution'] })
                  }
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="notice-box info" style={{ display: 'flex', gap: 8, alignItems: 'flex-start' }}>
            <Info size={14} style={{ flexShrink: 0, marginTop: 2 }} />
            <span>
              Resizing uses {isImage ? 'Pillow Lanczos' : 'FFmpeg Lanczos'} interpolation.
              Upscaling to 1080p or 4K does not synthesize genuine AI super-resolution detail.
            </span>
          </div>

          <div className="field-row">
            <label className="field">
              <span className="field-label">Output Format</span>
              <select
                className="select"
                value={edit.output_format}
                onChange={(e) => onEditChange({ output_format: e.target.value })}
              >
                <option value="original">Keep original</option>
                {isImage ? (
                  <>
                    <option value="png">PNG (lossless)</option>
                    <option value="jpg">JPG</option>
                    <option value="webp">WebP</option>
                    <option value="bmp">BMP</option>
                  </>
                ) : (
                  <>
                    <option value="mp4">MP4</option>
                    <option value="mov">MOV</option>
                    <option value="mkv">MKV</option>
                  </>
                )}
              </select>
            </label>

            {isImage ? (
              <label className="field">
                <span className="field-label">JPG / WebP Quality ({edit.image_quality})</span>
                <input
                  type="range"
                  className="range-input"
                  min={50}
                  max={100}
                  value={edit.image_quality}
                  onChange={(e) => onEditChange({ image_quality: Number(e.target.value) })}
                />
              </label>
            ) : (
              <label className="field">
                <span className="field-label">Video Codec</span>
                <select
                  className="select"
                  value={edit.video_codec}
                  onChange={(e) =>
                    onEditChange({
                      video_codec: e.target.value as EditOptionsState['video_codec'],
                    })
                  }
                >
                  <option value="auto">Auto (H.264)</option>
                  <option value="h264">H.264 (libx264)</option>
                  <option value="hevc">HEVC / H.265</option>
                  <option value="vp9">VP9</option>
                  <option value="copy">Stream Copy (when unedited)</option>
                </select>
              </label>
            )}
          </div>
        </Accordion>
      )}

      {showEditControls && (
        <Accordion title="Clarity, Exposure & Denoise" defaultOpen>
          <div className="field">
            <span className="field-label">Clarity Preset</span>
            <div className="pill-group">
              {(['off', 'natural', 'crisp', 'ultra', 'vivid', 'custom'] as const).map((preset) => (
                <button
                  key={preset}
                  type="button"
                  className={`seg-pill ${edit.clarity_preset === preset ? 'active' : ''}`}
                  onClick={() => {
                    const vals = CLARITY_PRESETS[preset] || {};
                    onEditChange({ clarity_preset: preset, ...vals });
                  }}
                >
                  {preset.charAt(0).toUpperCase() + preset.slice(1)}
                </button>
              ))}
            </div>
          </div>

          <div className="slider-field">
            <div className="slider-head">
              <span>Clarity (Local Detail)</span>
              <span className="range-val">{edit.clarity.toFixed(2)}</span>
            </div>
            <input
              type="range"
              className="range-input"
              min={0}
              max={2}
              step={0.05}
              value={edit.clarity}
              onChange={(e) =>
                onEditChange({ clarity_preset: 'custom', clarity: Number(e.target.value) })
              }
            />
          </div>

          <div className="slider-field">
            <div className="slider-head">
              <span>Sharpness</span>
              <span className="range-val">{edit.sharpness.toFixed(2)}</span>
            </div>
            <input
              type="range"
              className="range-input"
              min={0.5}
              max={2.5}
              step={0.05}
              value={edit.sharpness}
              onChange={(e) =>
                onEditChange({ clarity_preset: 'custom', sharpness: Number(e.target.value) })
              }
            />
          </div>

          <div className="slider-field">
            <div className="slider-head">
              <span>Exposure (EV)</span>
              <span className="range-val">
                {edit.exposure >= 0 ? `+${edit.exposure.toFixed(2)}` : edit.exposure.toFixed(2)}
              </span>
            </div>
            <input
              type="range"
              className="range-input"
              min={-2}
              max={2}
              step={0.1}
              value={edit.exposure}
              onChange={(e) => onEditChange({ exposure: Number(e.target.value) })}
            />
          </div>

          <div className="field-row">
            <div className="slider-field">
              <div className="slider-head">
                <span>Contrast</span>
                <span className="range-val">{edit.contrast.toFixed(2)}</span>
              </div>
              <input
                type="range"
                className="range-input"
                min={0.5}
                max={2}
                step={0.05}
                value={edit.contrast}
                onChange={(e) =>
                  onEditChange({ clarity_preset: 'custom', contrast: Number(e.target.value) })
                }
              />
            </div>
            <div className="slider-field">
              <div className="slider-head">
                <span>Brightness</span>
                <span className="range-val">{edit.brightness.toFixed(2)}</span>
              </div>
              <input
                type="range"
                className="range-input"
                min={0.5}
                max={2}
                step={0.05}
                value={edit.brightness}
                onChange={(e) =>
                  onEditChange({ clarity_preset: 'custom', brightness: Number(e.target.value) })
                }
              />
            </div>
          </div>

          <div className="slider-field">
            <div className="slider-head">
              <span>Saturation</span>
              <span className="range-val">{edit.saturation.toFixed(2)}</span>
            </div>
            <input
              type="range"
              className="range-input"
              min={0}
              max={2}
              step={0.05}
              value={edit.saturation}
              onChange={(e) =>
                onEditChange({ clarity_preset: 'custom', saturation: Number(e.target.value) })
              }
            />
          </div>

          <div className="field-row">
            <label className="field">
              <span className="field-label">Pixel Denoise</span>
              <select
                className="select"
                value={edit.denoise}
                onChange={(e) =>
                  onEditChange({
                    clarity_preset: 'custom',
                    denoise: e.target.value as EditOptionsState['denoise'],
                  })
                }
              >
                <option value="off">Off</option>
                <option value="light">Light (Edge-preserving)</option>
                <option value="medium">Medium</option>
              </select>
            </label>
            <div className="field" style={{ justifyContent: 'flex-end' }}>
              <label className="check-row">
                <input
                  type="checkbox"
                  checked={edit.auto_tone}
                  onChange={(e) =>
                    onEditChange({ clarity_preset: 'custom', auto_tone: e.target.checked })
                  }
                />
                Auto-tone dynamic range
              </label>
            </div>
          </div>
        </Accordion>
      )}

      {showEditControls && (
        <Accordion title={isImage ? 'Crop, Aspect & Orientation' : 'Trim, Speed, Crop & Audio'}>
          <div className="field-row">
            <label className="field">
              <span className="field-label">Aspect Ratio</span>
              <select
                className="select"
                value={edit.aspect_ratio}
                onChange={(e) =>
                  onEditChange({
                    aspect_ratio: e.target.value as EditOptionsState['aspect_ratio'],
                  })
                }
              >
                <option value="original">Original</option>
                <option value="16:9">16:9 Widescreen</option>
                <option value="9:16">9:16 Vertical</option>
                <option value="1:1">1:1 Square</option>
                <option value="4:5">4:5 Portrait</option>
                <option value="4:3">4:3 Classic</option>
                <option value="3:2">3:2 Photo</option>
              </select>
            </label>
            <label className="field">
              <span className="field-label">Rotate</span>
              <select
                className="select"
                value={edit.rotate}
                onChange={(e) =>
                  onEditChange({ rotate: Number(e.target.value) as EditOptionsState['rotate'] })
                }
              >
                <option value={0}>0°</option>
                <option value={90}>90° CW</option>
                <option value={180}>180°</option>
                <option value={270}>270° CW</option>
              </select>
            </label>
          </div>

          <div className="field-row">
            <label className="check-row">
              <input
                type="checkbox"
                checked={edit.flip_h}
                onChange={(e) => onEditChange({ flip_h: e.target.checked })}
              />
              Flip horizontal
            </label>
            <label className="check-row">
              <input
                type="checkbox"
                checked={edit.flip_v}
                onChange={(e) => onEditChange({ flip_v: e.target.checked })}
              />
              Flip vertical
            </label>
          </div>

          <div className="field-row">
            <label className="field">
              <span className="field-label">Crop X / Y (0–1, optional)</span>
              <div style={{ display: 'flex', gap: 6 }}>
                <input
                  type="number"
                  className="input"
                  min={0}
                  max={0.95}
                  step={0.05}
                  placeholder="X"
                  value={edit.crop_x ?? ''}
                  onChange={(e) =>
                    onEditChange({
                      crop_x: e.target.value === '' ? null : Number(e.target.value),
                    })
                  }
                />
                <input
                  type="number"
                  className="input"
                  min={0}
                  max={0.95}
                  step={0.05}
                  placeholder="Y"
                  value={edit.crop_y ?? ''}
                  onChange={(e) =>
                    onEditChange({
                      crop_y: e.target.value === '' ? null : Number(e.target.value),
                    })
                  }
                />
              </div>
            </label>
            <label className="field">
              <span className="field-label">Crop W / H (0–1, optional)</span>
              <div style={{ display: 'flex', gap: 6 }}>
                <input
                  type="number"
                  className="input"
                  min={0.05}
                  max={1}
                  step={0.05}
                  placeholder="W"
                  value={edit.crop_w ?? ''}
                  onChange={(e) =>
                    onEditChange({
                      crop_w: e.target.value === '' ? null : Number(e.target.value),
                    })
                  }
                />
                <input
                  type="number"
                  className="input"
                  min={0.05}
                  max={1}
                  step={0.05}
                  placeholder="H"
                  value={edit.crop_h ?? ''}
                  onChange={(e) =>
                    onEditChange({
                      crop_h: e.target.value === '' ? null : Number(e.target.value),
                    })
                  }
                />
              </div>
            </label>
          </div>

          {!isImage && (
            <>
              <div className="field-row">
                <label className="field">
                  <span className="field-label">Trim Start (s)</span>
                  <input
                    type="number"
                    className="input"
                    min={0}
                    step={0.1}
                    placeholder="0.0"
                    value={edit.trim_start ?? ''}
                    onChange={(e) =>
                      onEditChange({
                        trim_start: e.target.value === '' ? null : Number(e.target.value),
                      })
                    }
                  />
                </label>
                <label className="field">
                  <span className="field-label">Trim End (s)</span>
                  <input
                    type="number"
                    className="input"
                    min={0.1}
                    step={0.1}
                    placeholder="Full"
                    value={edit.trim_end ?? ''}
                    onChange={(e) =>
                      onEditChange({
                        trim_end: e.target.value === '' ? null : Number(e.target.value),
                      })
                    }
                  />
                </label>
              </div>
              <div className="field-row">
                <label className="field">
                  <span className="field-label">Playback Speed</span>
                  <select
                    className="select"
                    value={edit.speed}
                    onChange={(e) => onEditChange({ speed: Number(e.target.value) })}
                  >
                    <option value={0.5}>0.5x</option>
                    <option value={0.75}>0.75x</option>
                    <option value={1}>1.0x (Normal)</option>
                    <option value={1.25}>1.25x</option>
                    <option value={1.5}>1.5x</option>
                    <option value={2}>2.0x</option>
                  </select>
                </label>
                <div className="field" style={{ justifyContent: 'flex-end' }}>
                  <label className="check-row">
                    <input
                      type="checkbox"
                      checked={edit.preserve_audio}
                      onChange={(e) => onEditChange({ preserve_audio: e.target.checked })}
                    />
                    Preserve audio (copy when 1x)
                  </label>
                </div>
              </div>
            </>
          )}
        </Accordion>
      )}

      {mode !== 'edit' && (
        <Accordion title="Watermark Engine Options" defaultOpen={mode === 'watermark'}>
          {isImage ? (
            <>
              <div className="field-row">
                <label className="field">
                  <span className="field-label">Restoration Method</span>
                  <select
                    className="select"
                    value={wm.restoration_method}
                    onChange={(e) => onWmChange({ restoration_method: e.target.value })}
                  >
                    <option value="auto">Pinned Binary Engine (Default)</option>
                    <option value="reverse_alpha">Modular Reverse Alpha Blend</option>
                    <option value="inpaint_telea">OpenCV Telea Inpainting</option>
                    <option value="inpaint_ns">OpenCV Navier-Stokes Inpainting</option>
                  </select>
                </label>
                <label className="field">
                  <span className="field-label">Engine Cleanup</span>
                  <select
                    className="select"
                    value={wm.denoise}
                    onChange={(e) => onWmChange({ denoise: e.target.value })}
                  >
                    <option value="off">Off</option>
                    <option value="ai">AI Denoise</option>
                    <option value="ns">Navier-Stokes</option>
                    <option value="telea">Telea</option>
                    <option value="soft">Soft Blend</option>
                  </select>
                </label>
              </div>
              <div className="field-row">
                <label className="field">
                  <span className="field-label">Confidence Threshold</span>
                  <input
                    type="number"
                    className="input"
                    min={0}
                    max={1}
                    step={0.05}
                    value={wm.threshold}
                    onChange={(e) => onWmChange({ threshold: Number(e.target.value) })}
                  />
                </label>
                <label className="field">
                  <span className="field-label">Region Override (optional)</span>
                  <input
                    type="text"
                    className="input"
                    placeholder="br:auto or x,y,w,h"
                    value={wm.region}
                    onChange={(e) => onWmChange({ region: e.target.value })}
                  />
                </label>
              </div>
              <div className="field-row">
                <label className="check-row">
                  <input
                    type="checkbox"
                    checked={wm.legacy}
                    onChange={(e) => onWmChange({ legacy: e.target.checked })}
                  />
                  Pin legacy V1 profile
                </label>
                <label className="check-row">
                  <input
                    type="checkbox"
                    checked={wm.force}
                    onChange={(e) => onWmChange({ force: e.target.checked })}
                  />
                  Force override threshold
                </label>
              </div>
            </>
          ) : (
            <>
              <div className="field-row">
                <label className="field">
                  <span className="field-label">Mark Profile</span>
                  <select
                    className="select"
                    value={wm.mark}
                    onChange={(e) => onWmChange({ mark: e.target.value })}
                  >
                    <option value="auto">Auto (Gemini &amp; Veo)</option>
                    <option value="diamond">Gemini 3.5 Diamond</option>
                    <option value="veo">Veo Text</option>
                  </select>
                </label>
                <label className="field">
                  <span className="field-label">Resolution Variant</span>
                  <select
                    className="select"
                    value={wm.variant}
                    onChange={(e) => onWmChange({ variant: e.target.value })}
                  >
                    <option value="auto">Auto</option>
                    <option value="720p-1">720p-1</option>
                    <option value="720p-2">720p-2</option>
                  </select>
                </label>
              </div>
              <div className="field-row">
                <label className="field">
                  <span className="field-label">Confidence Threshold</span>
                  <input
                    type="number"
                    className="input"
                    min={0}
                    max={1}
                    step={0.05}
                    value={wm.threshold}
                    onChange={(e) => onWmChange({ threshold: Number(e.target.value) })}
                  />
                </label>
                <label className="field">
                  <span className="field-label">Region Override</span>
                  <input
                    type="text"
                    className="input"
                    placeholder="br:auto or x,y,w,h"
                    value={wm.region}
                    onChange={(e) => onWmChange({ region: e.target.value })}
                  />
                </label>
              </div>
              <label className="check-row">
                <input
                  type="checkbox"
                  checked={wm.auto_fallback}
                  onChange={(e) => onWmChange({ auto_fallback: e.target.checked })}
                />
                Auto-try temporal diamond, Veo &amp; Snap fallback
              </label>
              <div className="field-row">
                <label className="check-row">
                  <input
                    type="checkbox"
                    checked={wm.snap}
                    onChange={(e) => onWmChange({ snap: e.target.checked })}
                  />
                  Multi-scale Snap search
                </label>
                <label className="check-row">
                  <input
                    type="checkbox"
                    checked={wm.cpu}
                    onChange={(e) => onWmChange({ cpu: e.target.checked })}
                  />
                  Force CPU inference
                </label>
              </div>
            </>
          )}
        </Accordion>
      )}

      <Accordion title="Metadata & Privacy Controls">
        <div className="field-row">
          <label className="field">
            <span className="field-label">Title</span>
            <input
              type="text"
              className="input"
              placeholder="Optional title"
              value={metadata.title}
              onChange={(e) => onMetadataChange({ title: e.target.value })}
            />
          </label>
          <label className="field">
            <span className="field-label">Author / Artist</span>
            <input
              type="text"
              className="input"
              placeholder="Optional author"
              value={metadata.author}
              onChange={(e) => onMetadataChange({ author: e.target.value })}
            />
          </label>
        </div>
        <div className="field-row">
          <label className="field">
            <span className="field-label">Copyright</span>
            <input
              type="text"
              className="input"
              placeholder="Optional copyright"
              value={metadata.copyright}
              onChange={(e) => onMetadataChange({ copyright: e.target.value })}
            />
          </label>
          <label className="field">
            <span className="field-label">Comment</span>
            <input
              type="text"
              className="input"
              placeholder="Optional comment"
              value={metadata.comment}
              onChange={(e) => onMetadataChange({ comment: e.target.value })}
            />
          </label>
        </div>
        <div className="field-row">
          <label className="check-row">
            <input
              type="checkbox"
              checked={privacy.strip_gps}
              onChange={(e) => onPrivacyChange({ strip_gps: e.target.checked })}
            />
            Strip GPS coordinates
          </label>
          <label className="check-row">
            <input
              type="checkbox"
              checked={privacy.strip_device_ids}
              onChange={(e) => onPrivacyChange({ strip_device_ids: e.target.checked })}
            />
            Strip device serial IDs
          </label>
        </div>
        <div className="field-row">
          <label className="check-row">
            <input
              type="checkbox"
              checked={privacy.strip_camera_details}
              onChange={(e) => onPrivacyChange({ strip_camera_details: e.target.checked })}
            />
            Strip camera make/model
          </label>
          <label className="check-row">
            <input
              type="checkbox"
              checked={privacy.strip_location}
              onChange={(e) => onPrivacyChange({ strip_location: e.target.checked })}
            />
            Strip location tags
          </label>
        </div>
      </Accordion>
    </div>
  );
}
