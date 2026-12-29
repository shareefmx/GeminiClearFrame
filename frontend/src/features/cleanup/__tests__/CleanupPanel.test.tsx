import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { JobDetail } from '../../../lib/schemas';
import { CleanupPanel } from '../CleanupPanel';

const BASE_JOB: JobDetail = {
  id: 'job-clean-1',
  filename: 'camera_gps.jpg',
  mime: 'image/jpeg',
  size: 4096,
  sha256: 'a'.repeat(64),
  status: 'completed',
  operation: 'inspect',
  verdict: 'no_markers_found',
  explanation: 'No AI markers found. This does not prove that the file is not AI-generated.',
  created_at: '2026-12-29T08:00:00Z',
  evidence: [],
  events: [],
  c2pa: {
    manifest_present: false,
    manifest_valid: false,
    signature_trusted: false,
    failure_reasons: [],
    untrusted_signing_credential: false,
  },
  metadata: {},
  technical: {},
  watermark: null,
  frames: [],
  has_output: false,
  error_message: null,
};

describe('CleanupPanel', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('disables cleanup when C2PA manifest is present', () => {
    const queryClient = new QueryClient();
    const c2paJob: JobDetail = {
      ...BASE_JOB,
      c2pa: { ...BASE_JOB.c2pa!, manifest_present: true, manifest_valid: true },
    };

    render(
      <QueryClientProvider client={queryClient}>
        <CleanupPanel job={c2paJob} />
      </QueryClientProvider>,
    );

    expect(screen.getByText(/Cleanup disabled \(C2PA manifest present\)/i)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /clean selected metadata/i })).not.toBeInTheDocument();
  });

  it('confirms cleanup, displays tag diff, and offers verified download link', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(
        JSON.stringify({
          job_id: 'job-clean-1',
          original_sha256: 'a'.repeat(64),
          output_sha256: 'b'.repeat(64),
          removed_tags: ['EXIF:GPSLatitude'],
          preserved_evidence_count: 0,
          diff: [
            {
              tag: 'EXIF:GPSLatitude',
              before: '37.7749',
              after: null,
              status: 'removed',
            },
          ],
          download_url: '/api/jobs/job-clean-1/download',
        }),
        { status: 200 },
      ),
    );

    const queryClient = new QueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        <CleanupPanel job={BASE_JOB} />
      </QueryClientProvider>,
    );

    await userEvent.click(screen.getByRole('button', { name: /clean selected metadata/i }));
    expect(screen.getByRole('dialog', { name: /confirm privacy cleanup/i })).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: /run verified cleanup/i }));

    await waitFor(() => {
      expect(screen.getByText(/Verified copy created/i)).toBeInTheDocument();
    });
    expect(screen.getByText('EXIF:GPSLatitude')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /download cleaned file/i })).toHaveAttribute(
      'href',
      '/api/jobs/job-clean-1/download',
    );
  });
});
