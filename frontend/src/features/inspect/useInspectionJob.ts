import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ApiClientError, fetchJob, uploadMedia } from '../../lib/api';
import type { EventItem, JobDetail } from '../../lib/schemas';
import { subscribeJobEvents } from '../../lib/sse';

export function useInspectionJob(defaultOperation: string) {
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();
  const activeJobId = searchParams.get('jobId');

  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [liveEvents, setLiveEvents] = useState<EventItem[]>([]);
  const [connState, setConnState] = useState<
    'connecting' | 'live' | 'reconnecting' | 'closed'
  >('closed');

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
    const unsubscribe = subscribeJobEvents(activeJobId, {
      initialSeq: 0,
      onConnectionChange: setConnState,
      onEvent: (ev) => {
        setLiveEvents((prev) =>
          prev.some((p) => p.seq === ev.seq) ? prev : [...prev, ev],
        );
      },
      onDone: () => {
        void queryClient.invalidateQueries({ queryKey: ['job', activeJobId] });
        void queryClient.invalidateQueries({ queryKey: ['history'] });
      },
    });

    return () => {
      unsubscribe();
    };
  }, [activeJobId, queryClient]);

  const selectJob = (jobId: string) => {
    setUploadError(null);
    setSearchParams({ jobId });
  };

  const uploadSingle = async (file: File) => {
    setUploadError(null);
    setUploading(true);
    try {
      const { jobId } = await uploadMedia(file, defaultOperation);
      setSearchParams({ jobId });
      return jobId;
    } catch (err) {
      if (err instanceof ApiClientError) {
        setUploadError(`${err.message} (${err.hint})`);
      } else {
        setUploadError('Upload failed. Please verify the backend is running.');
      }
      return null;
    } finally {
      setUploading(false);
    }
  };

  const job: JobDetail | null = jobQuery.data ?? null;
  const events = liveEvents.length > 0 ? liveEvents : (job?.events ?? []);

  return {
    activeJobId,
    job,
    isLoading: jobQuery.isLoading,
    isError: jobQuery.isError,
    uploading,
    uploadError,
    events,
    connState,
    selectJob,
    uploadSingle,
  };
}
