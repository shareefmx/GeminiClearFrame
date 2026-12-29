import {
  BookOpen,
  FileSearch,
  HelpCircle,
  History,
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

const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/inspect', label: 'Inspect', icon: FileSearch, end: false },
  { to: '/history', label: 'History', icon: History, end: false },
  { to: '/repo-notes', label: 'Repo Notes', icon: BookOpen, end: false },
  { to: '/settings', label: 'Settings', icon: Settings, end: false },
  { to: '/help', label: 'Help', icon: HelpCircle, end: false },
];

export function Sidebar({ theme, onToggleTheme, health, healthError }: SidebarProps) {
  return (
    <aside className="sidebar" aria-label="Main navigation">
      <div className="sidebar-brand">
        <div className="brand-tile" aria-hidden="true">
          <ShieldCheck size={20} />
        </div>
        <div className="brand-copy">
          <span className="brand-title">ProvenanceDesk</span>
          <span className="brand-subtitle">Media Inspector</span>
        </div>
      </div>

      <nav className="sidebar-nav">
        {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
            title={label}
          >
            <Icon size={18} aria-hidden="true" />
            <span className="nav-label">{label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="sidebar-footer">
        <div className="engine-card" aria-label="Engine status">
          <div className="engine-row">
            <span>C2PA</span>
            <span className="mono">
              {healthError ? 'offline' : health?.c2pa.available ? 'ready' : 'unavailable'}
            </span>
          </div>
          <div className="engine-row">
            <span>ExifTool</span>
            <span className="mono">
              {healthError ? 'offline' : health?.exiftool.available ? health.exiftool.version ?? 'ready' : 'missing'}
            </span>
          </div>
          <div className="engine-row">
            <span>ffprobe</span>
            <span className="mono">
              {healthError ? 'offline' : health?.ffprobe.available ? 'ready' : 'missing'}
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
