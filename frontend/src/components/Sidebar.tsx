import {
  Activity,
  Bot,
  Database,
  Eraser,
  FileSearch,
  Film,
  HelpCircle,
  History,
  Image as ImageIcon,
  Layers,
  LayoutDashboard,
  Moon,
  Settings,
  ShieldCheck,
  Sun,
} from 'lucide-react';
import { NavLink } from 'react-router-dom';
import type { HealthResponse } from '../lib/schemas';
import type { ThemeMode } from '../lib/theme';

interface SidebarProps {
  theme: ThemeMode;
  onToggleTheme: () => void;
  health?: HealthResponse;
  healthError?: boolean;
}

const NAV_GROUPS = [
  {
    section: 'MAIN',
    items: [
      { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
      { to: '/image-analyzer', label: 'Image Analyzer', icon: ImageIcon, end: false },
      { to: '/video-analyzer', label: 'Video Analyzer', icon: Film, end: false },
      { to: '/ai-detection', label: 'AI Detection', icon: Bot, end: false },
      { to: '/metadata', label: 'Metadata Inspector', icon: Database, end: false },
    ],
  },
  {
    section: 'TOOLS',
    items: [
      { to: '/privacy-cleanup', label: 'Privacy Cleanup', icon: Eraser, end: false },
      { to: '/batch', label: 'Batch Processing', icon: Layers, end: false },
      { to: '/history', label: 'Processing History', icon: History, end: false },
    ],
  },
  {
    section: 'SYSTEM',
    items: [
      { to: '/logs', label: 'Live Logs', icon: Activity, end: false },
      { to: '/settings', label: 'Settings', icon: Settings, end: false },
      { to: '/help', label: 'Help & Documentation', icon: HelpCircle, end: false },
    ],
  },
];

export function Sidebar({ theme, onToggleTheme, health, healthError }: SidebarProps) {
  return (
    <aside className="sidebar" aria-label="Main navigation">
      <div className="sidebar-brand">
        <div className="brand-tile" aria-hidden="true">
          <ShieldCheck size={20} />
        </div>
        <div className="brand-copy">
          <span className="brand-title">MediaLens</span>
          <span className="brand-subtitle">Local Intelligence v{health?.version ?? '1.0.0'}</span>
        </div>
      </div>

      <nav className="sidebar-nav">
        {NAV_GROUPS.map((group) => (
          <div key={group.section}>
            <div className="nav-section-label">{group.section}</div>
            {group.items.map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
                title={label}
              >
                <Icon size={17} aria-hidden="true" />
                <span className="nav-label">{label}</span>
              </NavLink>
            ))}
          </div>
        ))}
        <NavLink
          to="/inspect"
          className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
          title="Quick Inspect"
        >
          <FileSearch size={17} aria-hidden="true" />
          <span className="nav-label">Quick Inspect</span>
        </NavLink>
      </nav>

      <div className="sidebar-footer">
        <div className="engine-card" aria-label="Engine status">
          <div className="engine-row">
            <span>Processing</span>
            <span className="mono" style={{ color: 'var(--success)' }}>
              Local-only
            </span>
          </div>
          <div className="engine-row">
            <span>C2PA / ExifTool</span>
            <span className="mono">
              {healthError
                ? 'offline'
                : health?.c2pa.available && health?.exiftool.available
                  ? 'ready'
                  : 'degraded'}
            </span>
          </div>
          <div className="engine-row">
            <span>FFmpeg / CV</span>
            <span className="mono">
              {healthError
                ? 'offline'
                : health?.ffprobe.available && health?.image_engine?.available
                  ? 'ready'
                  : 'degraded'}
            </span>
          </div>
        </div>

        <button
          type="button"
          className="theme-toggle"
          onClick={onToggleTheme}
          aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`}
        >
          {theme === 'light' ? <Moon size={16} aria-hidden="true" /> : <Sun size={16} aria-hidden="true" />}
          <span className="theme-label">{theme === 'light' ? 'Dark mode' : 'Light mode'}</span>
        </button>
      </div>
    </aside>
  );
}
