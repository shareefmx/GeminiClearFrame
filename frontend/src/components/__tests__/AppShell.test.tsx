import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AppLayout } from '../../app/layout';
import { OverviewPage } from '../../pages/OverviewPage';
import { RepoNotesPage } from '../../pages/RepoNotesPage';

const MOCK_HEALTH = {
  status: 'ok',
  app: 'ProvenanceDesk',
  subtitle: 'Media Inspector',
  version: '0.1.0',
  c2pa: { available: true, version: '0.39.2', detail: 'ready' },
  exiftool: { available: true, version: '13.68', detail: 'ready' },
  ffprobe: { available: true, version: 'ffprobe 9.1', detail: 'ready' },
  storage: { ready: true, uploads_bytes: 0, outputs_bytes: 0, retained_hours: 24 },
};

describe('AppShell', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  it('renders navigation, health status, and toggles theme', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify(MOCK_HEALTH), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    );

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={['/']}>
          <Routes>
            <Route path="/" element={<AppLayout />}>
              <Route index element={<OverviewPage />} />
              <Route path="repo-notes" element={<RepoNotesPage />} />
            </Route>
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(screen.getAllByText('ProvenanceDesk').length).toBeGreaterThan(0);
    expect(
      screen.getByText(
        /No AI markers found\. This does not prove that the file is not AI-generated\./i,
      ),
    ).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText('All engines ready')).toBeInTheDocument();
    });

    const toggle = screen.getByRole('button', { name: /switch to dark mode/i });
    await userEvent.click(toggle);
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark');
  });
});
