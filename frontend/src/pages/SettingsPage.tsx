import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Button } from '../components/Button';
import { Card } from '../components/Card';
import { fetchHealth } from '../lib/api';
import {
  DEFAULT_PREFERENCES,
  loadPreferences,
  savePreferences,
  type LocalPreferences,
} from '../lib/settings';
import { getInitialTheme, type ThemeMode } from '../lib/theme';

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function SettingsPage() {
  const [theme, setTheme] = useState<ThemeMode>(() => getInitialTheme());
  const [prefs, setPrefs] = useState<LocalPreferences>(() => loadPreferences());
  const [savedNotice, setSavedNotice] = useState(false);

  const healthQuery = useQuery({
    queryKey: ['health'],
    queryFn: fetchHealth,
  });

  const handleThemeChange = (next: ThemeMode) => {
    setTheme(next);
    window.dispatchEvent(new CustomEvent('provlog-theme-change', { detail: next }));
  };

  const handleSave = () => {
    savePreferences(prefs);
    setSavedNotice(true);
    window.setTimeout(() => setSavedNotice(false), 1800);
  };

  const handleReset = () => {
    setPrefs(DEFAULT_PREFERENCES);
    savePreferences(DEFAULT_PREFERENCES);
    setSavedNotice(true);
    window.setTimeout(() => setSavedNotice(false), 1800);
  };

  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">Settings</h1>
          <p className="page-description">
            Theme, local retention preferences, upload size ceilings, and storage diagnostics.
          </p>
        </div>
      </div>

      <div className="two-col-grid">
        <Card title="Appearance & Upload Limits" subtitle="Persisted in browser local storage">
          <div style={{ display: 'grid', gap: 14 }}>
            <label style={{ display: 'grid', gap: 6 }}>
              <span style={{ fontWeight: 600 }}>Theme</span>
              <select
                value={theme}
                onChange={(e) => handleThemeChange(e.target.value as ThemeMode)}
                style={{
                  height: 38,
                  padding: '0 10px',
                  borderRadius: 9,
                  border: '1px solid var(--border)',
                  background: 'var(--surface)',
                  color: 'var(--text)',
                  font: 'inherit',
                }}
              >
                <option value="light">Light</option>
                <option value="dark">Dark</option>
              </select>
            </label>

            <label style={{ display: 'grid', gap: 6 }}>
              <span style={{ fontWeight: 600 }}>Automatic file retention (hours)</span>
              <input
                type="number"
                min={1}
                max={168}
                value={prefs.retentionHours}
                onChange={(e) =>
                  setPrefs((p) => ({ ...p, retentionHours: Number(e.target.value) || 24 }))
                }
                style={{
                  height: 38,
                  padding: '0 10px',
                  borderRadius: 9,
                  border: '1px solid var(--border)',
                  background: 'var(--surface)',
                  color: 'var(--text)',
                  font: 'inherit',
                }}
              />
            </label>

            <label style={{ display: 'grid', gap: 6 }}>
              <span style={{ fontWeight: 600 }}>Maximum image size (MB, server cap 25 MB)</span>
              <input
                type="number"
                min={1}
                max={25}
                value={prefs.maxImageMb}
                onChange={(e) =>
                  setPrefs((p) => ({ ...p, maxImageMb: Number(e.target.value) || 25 }))
                }
                style={{
                  height: 38,
                  padding: '0 10px',
                  borderRadius: 9,
                  border: '1px solid var(--border)',
                  background: 'var(--surface)',
                  color: 'var(--text)',
                  font: 'inherit',
                }}
              />
            </label>

            <label style={{ display: 'grid', gap: 6 }}>
              <span style={{ fontWeight: 600 }}>Maximum video size (MB, server cap 500 MB)</span>
              <input
                type="number"
                min={1}
                max={500}
                value={prefs.maxVideoMb}
                onChange={(e) =>
                  setPrefs((p) => ({ ...p, maxVideoMb: Number(e.target.value) || 500 }))
                }
                style={{
                  height: 38,
                  padding: '0 10px',
                  borderRadius: 9,
                  border: '1px solid var(--border)',
                  background: 'var(--surface)',
                  color: 'var(--text)',
                  font: 'inherit',
                }}
              />
            </label>

            <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
              <Button variant="primary" onClick={handleSave}>
                Save preferences
              </Button>
              <Button onClick={handleReset}>Reset defaults</Button>
              {savedNotice && <span style={{ color: 'var(--success)' }}>Saved</span>}
            </div>
          </div>
        </Card>

        <Card title="Local Storage & Application Info" subtitle="Live backend diagnostics">
          {healthQuery.data ? (
            <dl
              style={{
                margin: 0,
                display: 'grid',
                gridTemplateColumns: 'auto 1fr',
                gap: '8px 14px',
                fontSize: 13,
              }}
            >
              <dt style={{ color: 'var(--muted)' }}>Application</dt>
              <dd style={{ margin: 0 }}>
                {healthQuery.data.app} ({healthQuery.data.subtitle}) v{healthQuery.data.version}
              </dd>
              <dt style={{ color: 'var(--muted)' }}>Server retention</dt>
              <dd style={{ margin: 0 }} className="mono">
                {healthQuery.data.storage.retained_hours} hours
              </dd>
              <dt style={{ color: 'var(--muted)' }}>Stored uploads</dt>
              <dd style={{ margin: 0 }} className="mono">
                {formatBytes(healthQuery.data.storage.uploads_bytes)}
              </dd>
              <dt style={{ color: 'var(--muted)' }}>Cleaned outputs</dt>
              <dd style={{ margin: 0 }} className="mono">
                {formatBytes(healthQuery.data.storage.outputs_bytes)}
              </dd>
            </dl>
          ) : (
            <p style={{ margin: 0, color: 'var(--muted)' }}>
              Connecting to backend `/api/health`...
            </p>
          )}
        </Card>
      </div>
    </>
  );
}
