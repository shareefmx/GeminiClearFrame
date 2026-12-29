import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { InspectPage } from '../../pages/InspectPage';

class StubEventSource {
  public onopen: (() => void) | null = null;
  public onerror: (() => void) | null = null;
  private listeners: Record<string, ((ev: MessageEvent) => void)[]> = {};
  constructor() {
    queueMicrotask(() => {
      this.onopen?.();
      for (const cb of this.listeners['done'] ?? []) {
        cb({ data: JSON.stringify({ status: 'completed' }) } as MessageEvent);
      }
    });
  }
  addEventListener(type: string, cb: (ev: MessageEvent) => void) {
    this.listeners[type] = this.listeners[type] ?? [];
    this.listeners[type].push(cb);
  }
  close() {}
}

const JOB_RESPONSE = {
  id: 'job-abc',
  filename: 'gemini_demo.png',
  mime: 'image/png',
  size: 2048,
  sha256: 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
  status: 'completed',
  verdict: 'likely_ai_generated',
  explanation: 'Detected a visible Gemini or Veo corner watermark via read-only template matching.',
  created_at: '2026-12-29T08:00:00Z',
  evidence: [
    {
      source: 'visible_watermark',
      field: 'gemini_watermark',
      value: 'Detected in bottom-right region (template match score: 0.91)',
      strength: 'unsigned',
    },
  ],
  events: [
    {
      seq: 1,
      time: '2026-12-29T08:00:00Z',
      level: 'info',
      step: 'upload',
      message: 'Validated image/png',
      progress: 15,
    },
  ],
  c2pa: {
    manifest_present: false,
    manifest_valid: false,
    signature_trusted: false,
    failure_reasons: [],
    untrusted_signing_credential: false,
  },
  metadata: { 'PNG:ImageWidth': 640 },
  watermark: {
    detected: true,
    kind: 'gemini_watermark',
    confidence: 0.91,
    frames_sampled: 1,
    box: {
      x: 580,
      y: 420,
      width: 36,
      height: 36,
      image_width: 640,
      image_height: 480,
      frame_index: null,
    },
  },
  has_output: false,
  error_message: null,
};

describe('InspectPage', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('uploads file, shows verdict, evidence, and toggles watermark highlight box', async () => {
    vi.stubGlobal('EventSource', StubEventSource);
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith('/api/inspect')) {
        return new Response(JSON.stringify({ jobId: 'job-abc' }), { status: 202 });
      }
      if (url.includes('/api/jobs/job-abc')) {
        return new Response(JSON.stringify(JOB_RESPONSE), { status: 200 });
      }
      return new Response('{}', { status: 404 });
    });

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={['/inspect']}>
          <Routes>
            <Route path="/inspect" element={<InspectPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const input = screen.getByLabelText(/select media file to inspect/i);
    const file = new File([new Uint8Array([137, 80, 78, 71])], 'gemini_demo.png', {
      type: 'image/png',
    });
    fireEvent.change(input, { target: { files: [file] } });

    await waitFor(() => {
      expect(screen.getByText('Likely AI generated (visible watermark)')).toBeInTheDocument();
    });

    expect(screen.getByText(/Unsigned \(editable by anyone\)/i)).toBeInTheDocument();
    expect(screen.getByTestId('watermark-highlight-box')).toBeInTheDocument();

    const hideBtn = screen.getByRole('button', { name: /hide box/i });
    await userEvent.click(hideBtn);
    expect(screen.queryByTestId('watermark-highlight-box')).not.toBeInTheDocument();
  });

  it('displays structured API error on invalid upload', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(
        JSON.stringify({
          code: 'INVALID_FILE',
          message: 'Unsupported file format.',
          hint: 'Upload a valid JPG, PNG, WebP, MP4, or MOV file.',
        }),
        { status: 400 },
      ),
    );

    const queryClient = new QueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={['/inspect']}>
          <Routes>
            <Route path="/inspect" element={<InspectPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const input = screen.getByLabelText(/select media file to inspect/i);
    const badFile = new File(['hello'], 'bad.txt', { type: 'text/plain' });
    fireEvent.change(input, { target: { files: [badFile] } });

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Unsupported file format.');
    });
  });
});
