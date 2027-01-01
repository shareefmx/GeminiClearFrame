import { useCallback, useEffect, useState } from 'react';
import {
  FileImage,
  FileVideo,
  HelpCircle,
  History,
  Info,
  Layers,
  LayoutDashboard,
  Menu,
  Moon,
  Settings,
  ShieldCheck,
  Sparkles,
  Sun,
  X,
} from 'lucide-react';
import type { HealthResponse, JobRecord, PageId, StagedMedia, ThemeMode } from './types';
import { api } from './api';
import { ConfirmModal } from './components/ConfirmModal';
import { HelpModal } from './components/HelpModal';
import { LiveLogModal } from './components/LiveLogModal';
import { AboutPage } from './pages/AboutPage';
import { BatchPage } from './pages/BatchPage';
import { DashboardPage } from './pages/DashboardPage';
import { EnhancePage } from './pages/EnhancePage';
import { HistoryPage } from './pages/HistoryPage';
import { MediaStudioPage } from './pages/MediaStudioPage';
import { MetadataPage } from './pages/MetadataPage';
import { SettingsPage } from './pages/SettingsPage';

const THEME_STORAGE_KEY = 'geminiclearframe.theme';

const NAV_ITEMS: Array<{ id: PageId; label: string; group: 'studio' | 'tools'; icon: typeof LayoutDashboard }> = [
  { id: 'overview', label: 'Dashboard', group: 'studio', icon: LayoutDashboard },
  { id: 'image-studio', label: 'Image Studio', group: 'studio', icon: FileImage },
  { id: 'video-studio', label: 'Video Studio', group: 'studio', icon: FileVideo },
  { id: 'batch', label: 'Batch Processing', group: 'studio', icon: Layers },
  { id: 'enhance', label: 'Media Enhancement', group: 'studio', icon: Sparkles },
  { id: 'metadata', label: 'Metadata Inspector', group: 'tools', icon: ShieldCheck },
  { id: 'history', label: 'Processing History', group: 'tools', icon: History },
  { id: 'settings', label: 'Settings', group: 'tools', icon: Settings },
  { id: 'about', label: 'About', group: 'tools', icon: Info },
];

const PAGE_LABELS: Record<PageId, string> = {
  overview: 'Dashboard',
  'image-studio': 'Image Studio',
  'video-studio': 'Video Studio',
  batch: 'Batch Processing',
  enhance: 'Media Enhancement',
  metadata: 'Metadata Inspector',
  history: 'Processing History',
  settings: 'Settings',
  about: 'About',
};

export function App() {
  const [page, setPage] = useState<PageId>('overview');
  const [theme, setTheme] = useState<ThemeMode>(() => {
    try {
      const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
      return saved === 'light' || saved === 'dark' ? saved : 'dark';
    } catch {
      return 'dark';
    }
  });
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [booting, setBooting] = useState(true);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [logJobId, setLogJobId] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<JobRecord | null>(null);
  const [banner, setBanner] = useState<{ msg: string; kind: 'success' | 'error' | 'warning' } | null>(
    null,
  );

  // Handoff state between pages
  const [pendingStaged, setPendingStaged] = useState<StagedMedia | null>(null);
  const [pendingJob, setPendingJob] = useState<JobRecord | null>(null);
  const [pendingBatchFiles, setPendingBatchFiles] = useState<File[]>([]);
  const [pendingMetadataJobId, setPendingMetadataJobId] = useState<string | null>(null);

  const notify = useCallback((msg: string, kind: 'success' | 'error' | 'warning') => {
    setBanner({ msg, kind });
    if (kind === 'success') {
      window.setTimeout(() => {
        setBanner((cur) => (cur?.msg === msg ? null : cur));
      }, 4000);
    }
  }, []);

  const refreshHealth = useCallback(async () => {
    try {
      const data = await api.getHealth();
      setHealth(data);
    } catch {
      // keep previous state if offline temporarily
    } finally {
      setBooting(false);
    }
  }, []);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // ignore storage errors
    }
  }, [theme]);

  useEffect(() => {
    refreshHealth();
    const timer = window.setInterval(refreshHealth, 8000);
    return () => window.clearInterval(timer);
  }, [refreshHealth]);

  const handleThemeToggle = () => {
    const next: ThemeMode = theme === 'dark' ? 'light' : 'dark';
    setTheme(next);
    api.saveSettings({ app: { theme: next } }).catch(() => {});
  };

  const navigate = (nextPage: PageId) => {
    setPage(nextPage);
    setSidebarOpen(false);
  };

  if (booting) {
    return (
      <div className="splash-screen">
        <img src="/logo.png" alt="GeminiClearFrame" className="splash-logo" />
        <div className="splash-title">GeminiClearFrame Studio</div>
        <div className="splash-sub">Connecting to local media workbench...</div>
      </div>
    );
  }

  const imgReady = Boolean(health?.engines?.image?.installed);
  const vidReady = Boolean(health?.engines?.video?.installed);
  const enginesReady = imgReady && vidReady;
  const activeCount = health?.dashboard_stats?.active ?? 0;

  return (
    <div className="app-shell">
      <div
        className={`sidebar-backdrop ${sidebarOpen ? 'open' : ''}`}
        onClick={() => setSidebarOpen(false)}
      />

      <aside className={`sidebar ${sidebarOpen ? 'open' : ''}`} aria-label="Primary navigation">
        <div className="sidebar-brand">
          <div className="brand-logo-frame">
            <img src="/logo.png" alt="GeminiClearFrame logo" className="brand-logo-img" />
          </div>
          <div className="brand-text">
            <span className="brand-name">GeminiClearFrame</span>
            <span className="brand-version">v{health?.version || '0.1.0'} · Local Studio</span>
          </div>
        </div>

        <div className="sidebar-scroll">
          <div>
            <div className="nav-section-label">Workspaces</div>
            <div className="nav-list">
              {NAV_ITEMS.filter((i) => i.group === 'studio').map((item) => {
                const Icon = item.icon;
                return (
                  <button
                    key={item.id}
                    type="button"
                    className={`nav-item ${page === item.id ? 'active' : ''}`}
                    onClick={() => navigate(item.id)}
                  >
                    <Icon size={16} />
                    <span>{item.label}</span>
                    {item.id === 'batch' && activeCount > 0 && (
                      <span className="nav-badge">{activeCount}</span>
                    )}
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <div className="nav-section-label">Inspection &amp; System</div>
            <div className="nav-list">
              {NAV_ITEMS.filter((i) => i.group === 'tools').map((item) => {
                const Icon = item.icon;
                return (
                  <button
                    key={item.id}
                    type="button"
                    className={`nav-item ${page === item.id ? 'active' : ''}`}
                    onClick={() => navigate(item.id)}
                  >
                    <Icon size={16} />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        <div className="sidebar-footer">
          <button
            type="button"
            className="engine-status-card"
            onClick={() => navigate('settings')}
          >
            <div className="engine-status-top">
              <span className={`status-dot ${enginesReady ? 'ok' : 'warn'}`} />
              <span>{enginesReady ? 'Engines Ready' : 'Setup Required'}</span>
            </div>
            <div className="engine-status-sub">
              Img {health?.engines?.image?.version || '—'} · Vid{' '}
              {health?.engines?.video?.version || '—'}
            </div>
          </button>
        </div>
      </aside>

      <div className="main-column">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="sidebar-toggle"
              aria-label="Toggle menu"
              onClick={() => setSidebarOpen((o) => !o)}
            >
              <Menu size={17} />
            </button>
            <img src="/logo.png" alt="GeminiClearFrame" className="topbar-mobile-logo" />
            <h1 className="topbar-title">{PAGE_LABELS[page]}</h1>
          </div>

          <div className="topbar-actions">
            <button
              type="button"
              className="health-chip"
              onClick={() => navigate('settings')}
              title="System health & engines"
            >
              <span className={`status-dot ${health ? (enginesReady ? 'ok' : 'warn') : 'err'}`} />
              <span className="health-chip-text">
                {health ? (enginesReady ? 'Localhost Healthy' : 'Engine Check') : 'Offline'}
              </span>
            </button>
            <button
              type="button"
              className="icon-btn"
              onClick={handleThemeToggle}
              aria-label="Toggle theme"
              title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
            >
              {theme === 'dark' ? <Sun size={15} /> : <Moon size={15} />}
            </button>
            <button
              type="button"
              className="icon-btn"
              onClick={() => navigate('settings')}
              aria-label="Settings"
              title="Settings"
            >
              <Settings size={15} />
            </button>
            <button
              type="button"
              className="icon-btn"
              onClick={() => setHelpOpen(true)}
              aria-label="Help"
              title="Help & Documentation"
            >
              <HelpCircle size={15} />
            </button>
          </div>
        </header>

        <main className="content-container">
          {banner && (
            <div className={`banner ${banner.kind}`} role="status">
              <span>{banner.msg}</span>
              <button
                type="button"
                className="icon-btn"
                style={{ height: 26, padding: '0 6px' }}
                onClick={() => setBanner(null)}
                aria-label="Dismiss banner"
              >
                <X size={14} />
              </button>
            </div>
          )}

          {page === 'overview' && (
            <DashboardPage
              stats={health?.dashboard_stats || null}
              onNavigate={navigate}
              onOpenStaged={(staged, targetPage) => {
                setPendingStaged(staged);
                navigate(targetPage);
              }}
              onOpenBatchFiles={(files) => {
                setPendingBatchFiles(files);
                navigate('batch');
              }}
              onOpenJob={(job) => {
                setPendingJob(job);
                navigate(job.media_type === 'video' ? 'video-studio' : 'image-studio');
              }}
              onOpenLog={(jid) => setLogJobId(jid)}
              onAskDelete={(job) => setDeleteTarget(job)}
              onRefreshGlobal={refreshHealth}
              onNotify={notify}
            />
          )}

          {page === 'image-studio' && (
            <MediaStudioPage
              studioKind="image"
              initialStaged={pendingStaged?.media_type === 'image' ? pendingStaged : null}
              initialJob={pendingJob?.media_type === 'image' ? pendingJob : null}
              onClearInitial={() => {
                setPendingStaged(null);
                setPendingJob(null);
              }}
              onOpenLog={(jid) => setLogJobId(jid)}
              onInspectMetadata={(jid) => {
                setPendingMetadataJobId(jid);
                navigate('metadata');
              }}
              onRefreshGlobal={refreshHealth}
              onNotify={notify}
            />
          )}

          {page === 'video-studio' && (
            <MediaStudioPage
              studioKind="video"
              initialStaged={pendingStaged?.media_type === 'video' ? pendingStaged : null}
              initialJob={pendingJob?.media_type === 'video' ? pendingJob : null}
              onClearInitial={() => {
                setPendingStaged(null);
                setPendingJob(null);
              }}
              onOpenLog={(jid) => setLogJobId(jid)}
              onInspectMetadata={(jid) => {
                setPendingMetadataJobId(jid);
                navigate('metadata');
              }}
              onRefreshGlobal={refreshHealth}
              onNotify={notify}
            />
          )}

          {page === 'batch' && (
            <BatchPage
              initialFiles={pendingBatchFiles}
              queuePaused={Boolean(health?.dashboard_stats?.queue_paused)}
              onClearInitialFiles={() => setPendingBatchFiles([])}
              onOpenLog={(jid) => setLogJobId(jid)}
              onRefreshGlobal={refreshHealth}
              onNotify={notify}
            />
          )}

          {page === 'enhance' && (
            <EnhancePage
              onOpenLog={(jid) => setLogJobId(jid)}
              onRefreshGlobal={refreshHealth}
              onNotify={notify}
            />
          )}

          {page === 'metadata' && (
            <MetadataPage
              initialJobId={pendingMetadataJobId}
              onClearInitial={() => setPendingMetadataJobId(null)}
              onNotify={notify}
            />
          )}

          {page === 'history' && (
            <HistoryPage
              onOpenJob={(job) => {
                setPendingJob(job);
                navigate(job.media_type === 'video' ? 'video-studio' : 'image-studio');
              }}
              onInspectMetadata={(jid) => {
                setPendingMetadataJobId(jid);
                navigate('metadata');
              }}
              onOpenLog={(jid) => setLogJobId(jid)}
              onAskDelete={(job) => setDeleteTarget(job)}
              onRefreshGlobal={refreshHealth}
              onNotify={notify}
            />
          )}

          {page === 'settings' && (
            <SettingsPage
              theme={theme}
              onThemeChange={(t) => {
                setTheme(t);
                api.saveSettings({ app: { theme: t } }).catch(() => {});
              }}
              onRefreshGlobal={refreshHealth}
              onNotify={notify}
            />
          )}

          {page === 'about' && <AboutPage health={health} />}
        </main>
      </div>

      <LiveLogModal
        jobId={logJobId}
        onClose={() => setLogJobId(null)}
        onStatusDone={refreshHealth}
      />

      <HelpModal open={helpOpen} onClose={() => setHelpOpen(false)} />

      <ConfirmModal
        open={Boolean(deleteTarget)}
        title="Delete History Record?"
        message={
          deleteTarget
            ? `Delete "${deleteTarget.filename}" and its local workspace copies from GeminiClearFrame history? Original files in your personal folders are never affected.`
            : ''
        }
        confirmLabel="Delete Record"
        danger
        onCancel={() => setDeleteTarget(null)}
        onConfirm={async () => {
          if (!deleteTarget) return;
          const targetId = deleteTarget.id;
          setDeleteTarget(null);
          try {
            await api.deleteJob(targetId);
            notify('Deleted history entry.', 'success');
            refreshHealth();
            if (pendingJob?.id === targetId) setPendingJob(null);
          } catch (err) {
            notify(err instanceof Error ? err.message : 'Delete failed', 'error');
          }
        }}
      />
    </div>
  );
}

export default App;
