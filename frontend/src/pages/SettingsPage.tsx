import { Card } from '../components/Card';

export function SettingsPage() {
  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">Settings</h1>
          <p className="page-description">
            Local theme, retention policy, and upload limits.
          </p>
        </div>
      </div>
      <Card title="Local Preferences" subtitle="Persisted in local browser storage">
        <p style={{ margin: 0, color: 'var(--muted)' }}>
          Theme preference is persisted automatically from the sidebar toggle. Retention (24 hours),
          image size limit (25 MB), and video size limit (500 MB) controls will be expanded in Phase 5.
        </p>
      </Card>
    </>
  );
}
