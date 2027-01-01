import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from './App';

const MOCK_HEALTH = {
  status: 'ok',
  app: 'GeminiClearFrame',
  version: '0.1.0',
  author: 'Muhammed Shareef M',
  homepage: 'https://shareefmottath.tech',
  data_dir: '/tmp/gcf',
  csrf_token: 'test-csrf',
  engines: {
    image: { installed: true, version: 'v0.3.2', platform: 'darwin/arm64', supported: true },
    video: { installed: true, version: 'v0.6.5-demo', platform: 'darwin/arm64', supported: true },
  },
  media_tools: {
    pillow: { available: true, version: '13.0.0' },
    opencv: { available: true, version: '4.11.0' },
    numpy: { available: true, version: '2.1.0' },
    ffmpeg: { available: true, path: '/usr/bin/ffmpeg' },
    ffprobe: { available: true, path: '/usr/bin/ffprobe' },
  },
  dashboard_stats: {
    total: 2,
    processed: 2,
    succeeded: 2,
    skipped: 0,
    failed: 0,
    cancelled: 0,
    queued: 0,
    running: 0,
    active: 0,
    images_count: 1,
    videos_count: 1,
    batches_count: 0,
    storage_bytes: 2048,
    queue_paused: false,
  },
};

describe('GeminiClearFrame Studio App', () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/api/health')) {
          return new Response(JSON.stringify(MOCK_HEALTH), { status: 200 });
        }
        if (url.includes('/api/jobs')) {
          return new Response(
            JSON.stringify({ items: [], total: 0, page: 1, page_size: 20, stats: {} }),
            { status: 200 },
          );
        }
        if (url.includes('/api/batches')) {
          return new Response(JSON.stringify({ items: [], total: 0 }), { status: 200 });
        }
        if (url.includes('/api/settings')) {
          return new Response(
            JSON.stringify({
              settings: {
                image: { denoise: 'off', threshold: 0.25 },
                video: { variant: 'auto', sigma: 50, cpu: false, ml: false },
                edit: {},
                app: {
                  theme: 'dark',
                  default_resolution: 'original',
                  default_output_format: 'original',
                  output_folder: '',
                  image_quality: 94,
                  video_crf: 18,
                  ffmpeg_preset: 'medium',
                  image_concurrency: 2,
                  preserve_c2pa: true,
                  strip_gps_by_default: false,
                  auto_clean_temp: true,
                },
              },
              data_dir: '/tmp/gcf',
              jobs_dir: '/tmp/gcf/jobs',
              engines: MOCK_HEALTH.engines,
              media_tools: MOCK_HEALTH.media_tools,
            }),
            { status: 200 },
          );
        }
        if (url.includes('/api/system/info')) {
          return new Response(
            JSON.stringify({
              app: 'GeminiClearFrame',
              version: '0.1.0',
              python_version: '3.12.14',
              platform: 'darwin/arm64',
              os_release: 'macOS',
              sqlite_version: '3.45.0',
              data_dir: '/tmp/gcf',
              jobs_dir: '/tmp/gcf/jobs',
              staged_dir: '/tmp/gcf/staged',
              disk: { total_bytes: 1000000000, used_bytes: 400000000, free_bytes: 600000000 },
              app_storage_bytes: 2048,
              engines: MOCK_HEALTH.engines,
              tools: MOCK_HEALTH.media_tools,
              dashboard_stats: MOCK_HEALTH.dashboard_stats,
            }),
            { status: 200 },
          );
        }
        return new Response(JSON.stringify({}), { status: 200 });
      }),
    );
  });

  it('renders dashboard stats, switches theme, and navigates across all workspaces', async () => {
    render(<App />);

    await waitFor(() => {
      expect(screen.getByText('GeminiClearFrame Studio')).toBeInTheDocument();
    });

    const nav = screen.getByLabelText('Primary navigation');
    expect(within(nav).getByText('Engines Ready')).toBeInTheDocument();

    // Theme toggle persists to localStorage and html data-theme
    const themeBtn = screen.getByRole('button', { name: /toggle theme/i });
    fireEvent.click(themeBtn);
    expect(document.documentElement.getAttribute('data-theme')).toBe('light');
    expect(window.localStorage.getItem('geminiclearframe.theme')).toBe('light');

    // Navigate through all studios & views
    fireEvent.click(within(nav).getByRole('button', { name: /image studio/i }));
    expect(screen.getByRole('heading', { name: 'Image Studio', level: 2 })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /clean \+ enhance/i })).toBeInTheDocument();

    fireEvent.click(within(nav).getByRole('button', { name: /video studio/i }));
    expect(screen.getByRole('heading', { name: 'Video Studio', level: 2 })).toBeInTheDocument();

    fireEvent.click(within(nav).getByRole('button', { name: /batch processing/i }));
    expect(screen.getByRole('heading', { name: 'Batch Processing', level: 2 })).toBeInTheDocument();

    fireEvent.click(within(nav).getByRole('button', { name: /media enhancement/i }));
    expect(screen.getByRole('heading', { name: 'Media Enhancement', level: 2 })).toBeInTheDocument();

    fireEvent.click(within(nav).getByRole('button', { name: /metadata inspector/i }));
    expect(
      screen.getByRole('heading', { name: /AI Provenance & Metadata Inspector/i }),
    ).toBeInTheDocument();

    fireEvent.click(within(nav).getByRole('button', { name: /processing history/i }));
    expect(screen.getByRole('heading', { name: 'Processing History', level: 2 })).toBeInTheDocument();

    fireEvent.click(within(nav).getByRole('button', { name: /^settings$/i }));
    await waitFor(() => {
      expect(screen.getByText(/System Health & Processing Engines/i)).toBeInTheDocument();
    });

    fireEvent.click(within(nav).getByRole('button', { name: /^about$/i }));
    expect(screen.getByText(/Responsible Use & Attribution/i)).toBeInTheDocument();

    // Open Help modal
    fireEvent.click(screen.getByRole('button', { name: /^help$/i }));
    expect(screen.getByText(/Studio Guide & Reference/i)).toBeInTheDocument();
  });

  it('displays error banner when API request fails', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/api/health')) {
          return new Response(JSON.stringify(MOCK_HEALTH), { status: 200 });
        }
        return new Response(JSON.stringify({ detail: 'Database unreachable' }), { status: 500 });
      }),
    );

    render(<App />);
    await waitFor(() => {
      expect(screen.getByRole('status')).toHaveTextContent('Database unreachable');
    });
  });
});
