import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { BatchProcessingPage } from '../../pages/BatchProcessingPage';
import { ImageAnalyzerPage } from '../../pages/ImageAnalyzerPage';
import { LiveLogsPage } from '../../pages/LiveLogsPage';
import { MetadataInspectorPage } from '../../pages/MetadataInspectorPage';

class StubEventSource {
  public onopen: (() => void) | null = null;
  public onerror: (() => void) | null = null;
  private listeners: Record<string, ((ev: MessageEvent) => void)[]> = {};
  constructor() {
    queueMicrotask(() => this.onopen?.());
  }
  addEventListener(type: string, cb: (ev: MessageEvent) => void) {
    this.listeners[type] = this.listeners[type] ?? [];
    this.listeners[type].push(cb);
  }
  close() {}
}

describe('MediaLens Pages', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('renders ImageAnalyzerPage technical properties and 3-stage NCC scores', async () => {
    vi.stubGlobal('EventSource', StubEventSource);
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(
        JSON.stringify({
          id: 'job-img-1',
          filename: 'sample.png',
          mime: 'image/png',
          size: 4096,
          sha256: 'a'.repeat(64),
          status: 'completed',
          operation: 'image_analyze',
          verdict: 'likely_ai_generated',
          duration_ms: 42,
          explanation: 'Detected visible Gemini watermark.',
          created_at: '2026-12-29T08:00:00Z',
          evidence: [],
          events: [],
          metadata: { 'EXIF:Make': 'Test' },
          technical: {
            width: 640,
            height: 480,
            aspect_ratio: '4:3',
            color_space: 'RGB',
            bit_depth: 24,
            format: 'PNG',
            compression: 'standard',
            has_icc_profile: false,
            icc_profile_bytes: 0,
          },
          watermark: {
            detected: true,
            kind: 'gemini_watermark',
            confidence: 0.9,
            spatial_score: 0.92,
            gradient_score: 0.85,
            variance_score: 0.8,
            variant: 'V2 (Gemini 3.5+ 36px profile)',
            region: 'bottom-right',
            method: 'three_stage_ncc_read_only',
            duration_ms: 12,
            frames_sampled: 1,
            box: { x: 580, y: 420, width: 36, height: 36, image_width: 640, image_height: 480 },
          },
          frames: [],
          has_output: false,
        }),
        { status: 200 },
      ),
    );

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={['/image-analyzer?jobId=job-img-1']}>
          <Routes>
            <Route path="/image-analyzer" element={<ImageAnalyzerPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText(/640 × 480 \(4:3\)/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/three_stage_ncc_read_only/i)).toBeInTheDocument();
    expect(screen.getByTestId('watermark-highlight-box')).toBeInTheDocument();
  });

  it('renders MetadataInspectorPage search and JSON/CSV export links', async () => {
    vi.stubGlobal('EventSource', StubEventSource);
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(
        JSON.stringify({
          id: 'job-meta-1',
          filename: 'photo.jpg',
          mime: 'image/jpeg',
          size: 1024,
          sha256: 'b'.repeat(64),
          status: 'completed',
          operation: 'metadata_inspect',
          verdict: 'no_markers_found',
          created_at: '2026-12-29T08:00:00Z',
          evidence: [],
          events: [],
          metadata: { 'IFD0:Make': 'Fujifilm', 'GPS:GPSLatitude': '35.6' },
          technical: {},
          frames: [],
          has_output: false,
        }),
        { status: 200 },
      ),
    );

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={['/metadata?jobId=job-meta-1']}>
          <Routes>
            <Route path="/metadata" element={<MetadataInspectorPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText('IFD0:Make')).toBeInTheDocument();
    });
    expect(screen.getByRole('link', { name: /export csv/i })).toHaveAttribute(
      'href',
      '/api/jobs/job-meta-1/report?format=csv',
    );
    await userEvent.type(screen.getByLabelText(/search metadata fields/i), 'Fujifilm');
    expect(screen.queryByText('GPS:GPSLatitude')).not.toBeInTheDocument();
  });

  it('submits multi-file batch in BatchProcessingPage and displays LiveLogsPage events', async () => {
    vi.stubGlobal('EventSource', StubEventSource);
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith('/api/batches') && init?.method === 'POST') {
        return new Response(
          JSON.stringify({
            id: 'batch-1',
            name: 'Media Batch',
            status: 'completed',
            total_files: 1,
            completed_files: 1,
            failed_files: 0,
            created_at: '2026-12-29T08:00:00Z',
            jobs: [],
          }),
          { status: 202 },
        );
      }
      if (url.includes('/api/batches')) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      if (url.includes('/api/logs')) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: 1,
                job_id: 'j1',
                filename: 'clip.mp4',
                seq: 1,
                time: '2026-12-29T08:00:00Z',
                level: 'info',
                step: 'upload',
                message: 'Validated video/mp4',
                progress: 15,
              },
            ],
            total: 1,
          }),
          { status: 200 },
        );
      }
      return new Response('{}', { status: 404 });
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={['/batch']}>
          <Routes>
            <Route path="/batch" element={<BatchProcessingPage />} />
            <Route path="/logs" element={<LiveLogsPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const input = screen.getByLabelText(/select media file to inspect/i);
    const f = new File([new Uint8Array([1, 2, 3])], 'one.png', { type: 'image/png' });
    fireEvent.change(input, { target: { files: [f] } });

    await waitFor(() => {
      expect(fetchMock.mock.calls.some(([u, o]) => String(u).endsWith('/api/batches') && o?.method === 'POST')).toBe(
        true,
      );
    });

    const qcLogs = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qcLogs}>
        <MemoryRouter initialEntries={['/logs']}>
          <Routes>
            <Route path="/logs" element={<LiveLogsPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText(/Validated video\/mp4/)).toBeInTheDocument();
    });
  });
});
