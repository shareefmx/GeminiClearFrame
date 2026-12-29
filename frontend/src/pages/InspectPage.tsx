import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, Terminal } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Button } from '../components/Button';
import { Card } from '../components/Card';
import { Dropzone } from '../components/Dropzone';
import { EvidenceList } from '../components/EvidenceList';
import { LogTerminal } from '../components/LogTerminal';
import { Preview } from '../components/Preview';
import { CleanupPanel } from '../features/cleanup/CleanupPanel';
import { ApiClientError, fetchJob, uploadMedia } from '../lib/api';
import type { EventItem } from '../lib/schemas';
import { subscribeJobEvents } from '../lib/sse';

export function InspectPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();
  const activeJobId = searchParams.get('jobId');

  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [liveEvents, setLiveEvents] = useState<EventItem[]>([]);
  const [connState, setConnState] = useState<'connecting' | 'live' | 'reconnecting' | 'closed'>('closed');
  const [showLog, setShowLog] = useState(false);

  const jobQuery = useQuery({
    queryKey: ['job', activeJobId],
    queryFn: () => fetchJob(activeJobId!),
    enabled: Boolean(activeJobId),
  });

  useEffect(() => {
    if (!activeJobId) {
      setLiveEvents([]);
      setConnState('closed');
      return;
    }

    setLiveEvents([]);
    setShowLog(true);
    const unsubscribe = subscribeJobEvents(activeJobId, {
      initialSeq: 0,
      onConnectionChange: setConnState,
      onEvent: (ev) => {
        setLiveEvents((prev) => (prev.some((p) => p.seq === ev.seq) ? prev : [...prev, ev]));
      },
      onDone: () => {
        void queryClient.invalidateQueries({ queryKey: ['job', activeJobId] });
      },
    });

    return () => {
      unsubscribe();
    };
  }, [activeJobId, queryClient]);

  const handleFileSelected = async (file: File) => {
    setUploadError(null);
    setUploading(true);
    try {
      const { jobId } = await uploadMedia(file);
      setSearchParams({ jobId });
      setShowLog(true);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setUploadError(`${err.message} (${err.hint})`);
      } else {
        setUploadError('Upload failed. Please verify the backend is running.');
      }
    } finally {
      setUploading(false);
    }
  };

  const job = jobQuery.data ?? null;
  const displayedEvents = liveEvents.length > 0 ? liveEvents : (job?.events ?? []);

  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">Inspect</h1>
          <p className="page-description">
            Upload JPG, PNG, WebP, MP4, or MOV files locally to inspect provenance markers and verify privacy cleanup.
          </p>
        </div>
        {activeJobId && (
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            {job?.status === 'completed' && (
              <a
                href={`/api/jobs/${encodeURIComponent(activeJobId)}/report`}
                download
                className="btn"
              >
                <Download size={15} aria-hidden="true" />
                <span>Export JSON report</span>
              </a>
            )}
            <Button onClick={() => setShowLog((prev) => !prev)}>
              <Terminal size={15} aria-hidden="true" />
              <span>{showLog ? 'Hide log' : 'Show log'}</span>
            </Button>
          </div>
        )}
      </div>

      {showLog && activeJobId && (
        <LogTerminal
          events={displayedEvents}
          connectionState={connState}
          jobFilename={job?.filename ?? activeJobId}
        />
      )}

      <div className="three-col-grid">
        <Card title="Upload" subtitle="Processed strictly on localhost">
          <div style={{ display: 'grid', gap: 12 }}>
            <Dropzone onFileSelected={handleFileSelected} disabled={uploading} />
            {uploading && (
              <div style={{ fontSize: 13, color: 'var(--accent)' }}>
                Uploading and validating file...
              </div>
            )}
            {uploadError && (
              <div
                role="alert"
                style={{
                  padding: '10px 12px',
                  borderRadius: 9,
                  background: 'var(--danger-soft)',
                  color: 'var(--danger)',
                  fontSize: 12.5,
                }}
              >
                {uploadError}
              </div>
            )}
            {jobQuery.isError && (
              <div
                role="alert"
                style={{
                  padding: '10px 12px',
                  borderRadius: 9,
                  background: 'var(--danger-soft)',
                  color: 'var(--danger)',
                  fontSize: 12.5,
                }}
              >
                Failed to load inspection job.
              </div>
            )}
          </div>
        </Card>

        <Preview job={job} />

        <div style={{ display: 'grid', gap: 18 }}>
          <EvidenceList job={job} />
          <CleanupPanel job={job} />
        </div>
      </div>
    </>
  );
}
