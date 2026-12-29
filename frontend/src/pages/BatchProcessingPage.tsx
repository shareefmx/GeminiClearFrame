import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Pause, Play, RefreshCw, XCircle } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Button } from '../components/Button';
import { Card } from '../components/Card';
import { Dropzone } from '../components/Dropzone';
import { VerdictBadge } from '../components/VerdictBadge';
import { ApiClientError, batchAction, createBatch, fetchBatches } from '../lib/api';

export function BatchProcessingPage() {
  const queryClient = useQueryClient();
  const [batchName, setBatchName] = useState('Media Batch');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const batchesQuery = useQuery({
    queryKey: ['batches'],
    queryFn: fetchBatches,
    refetchInterval: 2000,
  });

  const createMutation = useMutation({
    mutationFn: (files: File[]) => createBatch(files, batchName),
    onSuccess: () => {
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ['batches'] });
      void queryClient.invalidateQueries({ queryKey: ['history'] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiClientError ? err.message : 'Batch upload failed.');
    },
  });

  const controlMutation = useMutation({
    mutationFn: ({ id, action }: { id: string; action: 'pause' | 'resume' | 'cancel' | 'retry' }) =>
      batchAction(id, action),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['batches'] });
    },
  });

  const batches = batchesQuery.data ?? [];

  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">Batch Processing</h1>
          <p className="page-description">
            Analyze multiple images and videos concurrently with persistent SQLite job tracking.
          </p>
        </div>
      </div>

      <Card title="New Batch Job" subtitle="Upload mixed images and videos">
        <div style={{ display: 'grid', gap: 12 }}>
          <label style={{ display: 'grid', gap: 6, maxWidth: 360 }}>
            <span style={{ fontWeight: 600 }}>Batch name</span>
            <input
              type="text"
              value={batchName}
              onChange={(e) => setBatchName(e.target.value)}
              style={{
                height: 38,
                padding: '0 10px',
                borderRadius: 9,
                border: '1px solid var(--border)',
                background: 'var(--surface)',
                color: 'var(--text)',
                font: 'inherit',
              }}
            />
          </label>
          <Dropzone
            multiple
            onFileSelected={(f) => createMutation.mutate([f])}
            onMultipleSelected={(fs) => createMutation.mutate(fs)}
            disabled={createMutation.isPending}
          />
          {errorMsg && (
            <div role="alert" style={{ padding: 10, borderRadius: 9, background: 'var(--danger-soft)', color: 'var(--danger)' }}>
              {errorMsg}
            </div>
          )}
        </div>
      </Card>

      <div style={{ display: 'grid', gap: 16 }}>
        {batches.length === 0 ? (
          <Card title="Batch Queue" subtitle="No batches submitted yet">
            <p style={{ margin: 0, color: 'var(--muted)' }}>
              Drop multiple files above to create a tracked batch job.
            </p>
          </Card>
        ) : (
          batches.map((batch) => (
            <Card
              key={batch.id}
              title={batch.name}
              subtitle={`${batch.completed_files}/${batch.total_files} completed · ${batch.failed_files} failed · status: ${batch.status}`}
              actions={
                <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                  {batch.status === 'running' && (
                    <Button
                      onClick={() => controlMutation.mutate({ id: batch.id, action: 'pause' })}
                    >
                      <Pause size={14} aria-hidden="true" />
                      <span>Pause</span>
                    </Button>
                  )}
                  {batch.status === 'paused' && (
                    <Button
                      onClick={() => controlMutation.mutate({ id: batch.id, action: 'resume' })}
                    >
                      <Play size={14} aria-hidden="true" />
                      <span>Resume</span>
                    </Button>
                  )}
                  {(batch.status === 'running' || batch.status === 'paused' || batch.status === 'queued') && (
                    <Button
                      onClick={() => controlMutation.mutate({ id: batch.id, action: 'cancel' })}
                    >
                      <XCircle size={14} aria-hidden="true" />
                      <span>Cancel</span>
                    </Button>
                  )}
                  {(batch.failed_files > 0 || batch.status === 'cancelled') && (
                    <Button
                      onClick={() => controlMutation.mutate({ id: batch.id, action: 'retry' })}
                    >
                      <RefreshCw size={14} aria-hidden="true" />
                      <span>Retry</span>
                    </Button>
                  )}
                </div>
              }
            >
              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12.5 }}>
                  <thead>
                    <tr style={{ borderBottom: '1px solid var(--border)', textAlign: 'left', color: 'var(--muted)' }}>
                      <th style={{ padding: '7px 8px' }}>Filename</th>
                      <th style={{ padding: '7px 8px' }}>Type</th>
                      <th style={{ padding: '7px 8px' }}>Status</th>
                      <th style={{ padding: '7px 8px' }}>Result</th>
                      <th style={{ padding: '7px 8px' }}>Duration</th>
                    </tr>
                  </thead>
                  <tbody>
                    {batch.jobs.map((job) => (
                      <tr key={job.id} style={{ borderBottom: '1px solid var(--border)' }}>
                        <td style={{ padding: '7px 8px' }}>
                          <Link
                            to={
                              job.mime.startsWith('video/')
                                ? `/video-analyzer?jobId=${encodeURIComponent(job.id)}`
                                : `/image-analyzer?jobId=${encodeURIComponent(job.id)}`
                            }
                            style={{ color: 'var(--accent)', fontWeight: 600 }}
                          >
                            {job.filename}
                          </Link>
                        </td>
                        <td className="mono" style={{ padding: '7px 8px' }}>{job.mime}</td>
                        <td className="mono" style={{ padding: '7px 8px' }}>{job.status}</td>
                        <td style={{ padding: '7px 8px' }}>
                          {job.verdict ? <VerdictBadge verdict={job.verdict} /> : '—'}
                        </td>
                        <td className="mono" style={{ padding: '7px 8px' }}>
                          {job.duration_ms != null ? `${job.duration_ms} ms` : '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          ))
        )}
      </div>
    </>
  );
}
