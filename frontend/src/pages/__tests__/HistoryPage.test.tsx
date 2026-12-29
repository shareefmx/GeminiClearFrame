import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { HistoryPage } from '../../pages/HistoryPage';

const HISTORY_DATA = {
  items: [
    {
      id: 'job-1111-2222',
      filename: 'sunset_ai.png',
      mime: 'image/png',
      size: 4096,
      sha256: 'abc123def4567890abc123def4567890abc123def4567890abc123def4567890',
      status: 'completed',
      verdict: 'ai_generated',
      created_at: '2026-12-29T08:00:00Z',
      has_output: false,
    },
  ],
  total: 1,
  page: 1,
  page_size: 10,
  stats: {
    total_inspected: 1,
    ai_generated: 1,
    ai_edited: 0,
    likely_ai_generated: 0,
    could_not_verify: 0,
    no_markers_found: 0,
  },
  recent_activity: [],
};

describe('HistoryPage', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('filters by search/verdict and requires confirmation before deleting', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (_url, init) => {
      if (init?.method === 'DELETE') {
        return new Response(JSON.stringify({ deleted: true, id: 'job-1111-2222' }), {
          status: 200,
        });
      }
      return new Response(JSON.stringify(HISTORY_DATA), { status: 200 });
    });

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={['/history']}>
          <Routes>
            <Route path="/history" element={<HistoryPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText('sunset_ai.png')).toBeInTheDocument();
    });

    await userEvent.selectOptions(screen.getByLabelText(/filter by verdict/i), 'ai_generated');
    await waitFor(() => {
      expect(fetchMock.mock.calls.some(([u]) => String(u).includes('verdict=ai_generated'))).toBe(
        true,
      );
    });

    await userEvent.click(screen.getByRole('button', { name: /delete sunset_ai\.png/i }));
    expect(screen.getByRole('dialog', { name: /confirm deletion/i })).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: /confirm delete/i }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        '/api/jobs/job-1111-2222?delete_files=false',
        expect.objectContaining({ method: 'DELETE' }),
      );
    });
  });
});
