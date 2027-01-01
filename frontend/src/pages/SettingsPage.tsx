import { useEffect, useState } from 'react';
import { HardDrive, RefreshCw, Save, Trash2, Wrench } from 'lucide-react';
import type { SettingsPayload, SystemInfoResponse, ThemeMode } from '../types';
import { api } from '../api';
import { formatBytes } from '../utils/format';

interface SettingsPageProps {
  theme: ThemeMode;
  onThemeChange: (t: ThemeMode) => void;
  onRefreshGlobal: () => void;
  onNotify: (msg: string, kind: 'success' | 'error' | 'warning') => void;
}

export function SettingsPage({
  theme,
  onThemeChange,
  onRefreshGlobal,
  onNotify,
}: SettingsPageProps) {
  const [settings, setSettings] = useState<SettingsPayload['settings'] | null>(null);
  const [sysInfo, setSysInfo] = useState<SystemInfoResponse | null>(null);
  const [saving, setSaving] = useState(false);
  const [reinstalling, setReinstalling] = useState(false);

  const loadAll = async () => {
    try {
      const [sRes, sysRes] = await Promise.all([api.getSettings(), api.getSystemInfo()]);
      setSettings(sRes.settings);
      setSysInfo(sysRes);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Failed to load settings', 'error');
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  if (!settings || !sysInfo) {
    return <div className="card">Loading settings &amp; system diagnostics...</div>;
  }

  const appCfg = settings.app;
  const imgCfg = settings.image;
  const vidCfg = settings.video;

  const saveAll = async () => {
    setSaving(true);
    try {
      const updated = await api.saveSettings({
        app: { ...appCfg, theme },
        image: imgCfg,
        video: vidCfg,
      });
      setSettings(updated.settings);
      onNotify('Settings saved.', 'success');
      onRefreshGlobal();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Failed to save settings', 'error');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <div className="page-header">
        <div>
          <h2 className="page-title">Settings &amp; System Diagnostics</h2>
          <p className="page-desc">
            Configure encoding defaults, storage, worker concurrency, metadata preferences, and
            verify local dependencies.
          </p>
        </div>
        <button type="button" className="btn btn-primary" disabled={saving} onClick={saveAll}>
          <Save size={14} />
          {saving ? 'Saving...' : 'Save Settings'}
        </button>
      </div>

      <div className="grid-2">
        <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <h3 className="card-title">Studio &amp; Output Defaults</h3>
          <div className="field-row">
            <label className="field">
              <span className="field-label">Appearance</span>
              <select
                className="select"
                value={theme}
                onChange={(e) => onThemeChange(e.target.value as ThemeMode)}
              >
                <option value="dark">Dark Mode</option>
                <option value="light">Light Mode</option>
              </select>
            </label>
            <label className="field">
              <span className="field-label">Default Resolution</span>
              <select
                className="select"
                value={appCfg.default_resolution}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    app: {
                      ...appCfg,
                      default_resolution: e.target.value as typeof appCfg.default_resolution,
                    },
                  })
                }
              >
                <option value="original">Original</option>
                <option value="480p">480p</option>
                <option value="720p">720p</option>
                <option value="1080p">1080p</option>
                <option value="2160p">2160p / 4K</option>
              </select>
            </label>
          </div>

          <div className="field-row">
            <label className="field">
              <span className="field-label">Default Format</span>
              <select
                className="select"
                value={appCfg.default_output_format}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    app: { ...appCfg, default_output_format: e.target.value },
                  })
                }
              >
                <option value="original">Keep original</option>
                <option value="png">PNG</option>
                <option value="jpg">JPG</option>
                <option value="webp">WebP</option>
                <option value="mp4">MP4</option>
              </select>
            </label>
            <label className="field">
              <span className="field-label">Image Worker Concurrency (1–4)</span>
              <input
                type="number"
                className="input"
                min={1}
                max={4}
                value={appCfg.image_concurrency}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    app: { ...appCfg, image_concurrency: Number(e.target.value) },
                  })
                }
              />
            </label>
          </div>

          <label className="field">
            <span className="field-label">Optional Auto-Export Folder (Absolute Path)</span>
            <input
              type="text"
              className="input"
              placeholder="Leave blank to store in OS user data directory only"
              value={appCfg.output_folder}
              onChange={(e) =>
                setSettings({
                  ...settings,
                  app: { ...appCfg, output_folder: e.target.value },
                })
              }
            />
          </label>

          <div className="field-row">
            <label className="field">
              <span className="field-label">Image Quality ({appCfg.image_quality})</span>
              <input
                type="range"
                className="range-input"
                min={50}
                max={100}
                value={appCfg.image_quality}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    app: { ...appCfg, image_quality: Number(e.target.value) },
                  })
                }
              />
            </label>
            <label className="field">
              <span className="field-label">Video CRF ({appCfg.video_crf})</span>
              <input
                type="range"
                className="range-input"
                min={12}
                max={35}
                value={appCfg.video_crf}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    app: { ...appCfg, video_crf: Number(e.target.value) },
                  })
                }
              />
            </label>
          </div>

          <label className="field">
            <span className="field-label">FFmpeg Encoding Preset</span>
            <select
              className="select"
              value={appCfg.ffmpeg_preset}
              onChange={(e) =>
                setSettings({
                  ...settings,
                  app: {
                    ...appCfg,
                    ffmpeg_preset: e.target.value as typeof appCfg.ffmpeg_preset,
                  },
                })
              }
            >
              <option value="ultrafast">Ultrafast</option>
              <option value="veryfast">Veryfast</option>
              <option value="fast">Fast</option>
              <option value="medium">Medium (Balanced)</option>
              <option value="slow">Slow (Best Compression)</option>
            </select>
          </label>

          <label className="check-row">
            <input
              type="checkbox"
              checked={appCfg.preserve_c2pa}
              onChange={(e) =>
                setSettings({ ...settings, app: { ...appCfg, preserve_c2pa: e.target.checked } })
              }
            />
            Warn before operations that invalidate C2PA Content Credentials
          </label>
        </div>

        <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <h3 className="card-title">Watermark Engine Defaults</h3>
          <div className="field-row">
            <label className="field">
              <span className="field-label">Image Denoise</span>
              <select
                className="select"
                value={String(imgCfg.denoise || 'off')}
                onChange={(e) =>
                  setSettings({ ...settings, image: { ...imgCfg, denoise: e.target.value } })
                }
              >
                <option value="off">Off</option>
                <option value="ai">AI denoise</option>
                <option value="ns">Navier-Stokes</option>
                <option value="telea">Telea</option>
                <option value="soft">Soft</option>
              </select>
            </label>
            <label className="field">
              <span className="field-label">Image Threshold</span>
              <input
                type="number"
                className="input"
                min={0}
                max={1}
                step={0.05}
                value={Number(imgCfg.threshold ?? 0.25)}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    image: { ...imgCfg, threshold: Number(e.target.value) },
                  })
                }
              />
            </label>
          </div>
          <div className="field-row">
            <label className="field">
              <span className="field-label">Video Variant</span>
              <select
                className="select"
                value={String(vidCfg.variant || 'auto')}
                onChange={(e) =>
                  setSettings({ ...settings, video: { ...vidCfg, variant: e.target.value } })
                }
              >
                <option value="auto">Auto</option>
                <option value="720p-1">720p-1</option>
                <option value="720p-2">720p-2</option>
              </select>
            </label>
            <label className="field">
              <span className="field-label">Video Sigma</span>
              <input
                type="number"
                className="input"
                min={1}
                max={150}
                value={Number(vidCfg.sigma ?? 50)}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    video: { ...vidCfg, sigma: Number(e.target.value) },
                  })
                }
              />
            </label>
          </div>
          <label className="check-row">
            <input
              type="checkbox"
              checked={Boolean(vidCfg.cpu)}
              onChange={(e) =>
                setSettings({ ...settings, video: { ...vidCfg, cpu: e.target.checked } })
              }
            />
            Force CPU inference for video denoiser by default
          </label>
          <label className="check-row">
            <input
              type="checkbox"
              checked={Boolean(vidCfg.ml)}
              onChange={(e) =>
                setSettings({ ...settings, video: { ...vidCfg, ml: e.target.checked } })
              }
            />
            Enable ML consensus assist by default
          </label>

          <div
            style={{
              marginTop: 8,
              paddingTop: 12,
              borderTop: '1px solid var(--border)',
              display: 'flex',
              flexDirection: 'column',
              gap: 8,
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
              <span style={{ fontWeight: 600 }}>Storage &amp; Temp Cache</span>
              <HardDrive size={15} className="muted" />
            </div>
            <dl className="kv-list">
              <dt>Data Folder</dt>
              <dd>{sysInfo.data_dir}</dd>
              <dt>App Storage</dt>
              <dd>{formatBytes(sysInfo.app_storage_bytes)}</dd>
              <dt>Disk Free</dt>
              <dd>{formatBytes(sysInfo.disk.free_bytes)}</dd>
            </dl>
            <div className="btn-row">
              <button
                type="button"
                className="btn btn-sm"
                onClick={async () => {
                  const res = await api.cleanupTemp();
                  onNotify(
                    `Cleaned ${res.cleaned.temp_files_removed} temp and ${res.cleaned.staged_items_removed} staged items.`,
                    'success',
                  );
                  loadAll();
                  onRefreshGlobal();
                }}
              >
                <Trash2 size={13} />
                Clean Temp Storage
              </button>
            </div>
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">System Health &amp; Processing Engines</h3>
            <p className="card-subtitle">
              {sysInfo.platform} · Python {sysInfo.python_version} · SQLite {sysInfo.sqlite_version}
            </p>
          </div>
          <div className="btn-row">
            <button type="button" className="btn btn-sm" onClick={loadAll}>
              <RefreshCw size={13} />
              Re-check
            </button>
            <button
              type="button"
              className="btn btn-sm btn-primary"
              disabled={reinstalling}
              onClick={async () => {
                setReinstalling(true);
                try {
                  await api.reinstallEngines();
                  onNotify('Engines verified and updated.', 'success');
                  await loadAll();
                  onRefreshGlobal();
                } catch (err) {
                  onNotify(err instanceof Error ? err.message : 'Engine verify failed', 'error');
                } finally {
                  setReinstalling(false);
                }
              }}
            >
              <Wrench size={13} />
              {reinstalling ? 'Verifying...' : 'Verify / Reinstall Engines'}
            </button>
          </div>
        </div>

        <div className="grid-3">
          {Object.entries(sysInfo.engines).map(([name, info]) => (
            <div key={name} className="notice-box">
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 4 }}>
                <span className={`status-dot ${info.installed ? 'ok' : 'err'}`} />
                <strong>{name.toUpperCase()} Engine</strong>
              </div>
              <div className="mono" style={{ fontSize: 12 }}>
                {info.installed ? `Installed (${info.version})` : 'Missing'}
              </div>
              <div className="muted mono" style={{ fontSize: 11, marginTop: 2 }}>
                SHA256: {info.sha256 ? `${info.sha256.slice(0, 16)}...` : '—'}
              </div>
            </div>
          ))}

          {Object.entries(sysInfo.tools).map(([name, t]) => (
            <div key={name} className="notice-box">
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 4 }}>
                <span className={`status-dot ${t.available ? 'ok' : 'warn'}`} />
                <strong>{name}</strong>
              </div>
              <div className="mono" style={{ fontSize: 12 }}>
                {t.available ? t.version || 'Available' : 'Not installed'}
              </div>
              {t.path && (
                <div className="muted mono" style={{ fontSize: 11, marginTop: 2, wordBreak: 'break-all' }}>
                  {t.path}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
