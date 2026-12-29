import { useQuery } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { Sidebar } from '../components/Sidebar';
import { Topbar } from '../components/Topbar';
import { fetchHealth } from '../lib/api';
import { applyTheme, getInitialTheme, type ThemeMode } from '../lib/theme';

const ROUTE_TITLES: Record<string, string> = {
  '/': 'Overview',
  '/inspect': 'Inspect',
  '/history': 'History',
  '/repo-notes': 'Repo Notes',
  '/settings': 'Settings',
  '/help': 'Help',
};

export function AppLayout() {
  const location = useLocation();
  const [theme, setTheme] = useState<ThemeMode>(() => getInitialTheme());

  useEffect(() => {
    applyTheme(theme);
  }, [theme]);

  useEffect(() => {
    const onThemeSync = (ev: Event) => {
      const mode = (ev as CustomEvent<ThemeMode>).detail;
      if (mode === 'light' || mode === 'dark') {
        setTheme(mode);
      }
    };
    window.addEventListener('provlog-theme-change', onThemeSync);
    return () => window.removeEventListener('provlog-theme-change', onThemeSync);
  }, []);

  const healthQuery = useQuery({
    queryKey: ['health'],
    queryFn: fetchHealth,
    refetchInterval: 30_000,
  });

  const pageTitle = ROUTE_TITLES[location.pathname] ?? 'ProvenanceDesk';

  return (
    <div className="app-shell">
      <Sidebar
        theme={theme}
        onToggleTheme={() => setTheme((prev) => (prev === 'light' ? 'dark' : 'light'))}
        health={healthQuery.data}
        healthError={healthQuery.isError}
      />

      <div className="app-main-wrap">
        <Topbar
          pageTitle={pageTitle}
          health={healthQuery.data}
          isLoading={healthQuery.isLoading}
          isError={healthQuery.isError}
        />

        <main className="app-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
