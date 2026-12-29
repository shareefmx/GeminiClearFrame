import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Download, ShieldCheck, Sparkles } from 'lucide-react';
import { useState } from 'react';
import { Button } from '../../components/Button';
import { Card } from '../../components/Card';
import { Modal } from '../../components/Modal';
import { TagDiff } from '../../components/TagDiff';
import { ApiClientError, cleanJobMetadata } from '../../lib/api';
import type { CleanCategory, CleanResponse, JobDetail } from '../../lib/schemas';

const CATEGORY_OPTIONS: { id: CleanCategory; label: string; detail: string }[] = [
  { id: 'gps', label: 'GPS coordinates', detail: 'Latitude, longitude, altitude, timestamps' },
  { id: 'serial', label: 'Device & camera serials', detail: 'Body, camera, and lens serial numbers' },
  { id: 'owner', label: 'Owner name & contact', detail: 'Artist, author, owner, copyright, contact' },
  {
    id: 'comments',
    label: 'Personal comments',
    detail: 'Non-AI descriptions & user comments (AI tags rejected)',
  },
];

export function CleanupPanel({ job }: { job: JobDetail | null }) {
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<CleanCategory[]>(['gps', 'serial', 'owner']);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [result, setResult] = useState<CleanResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const cleanMutation = useMutation({
    mutationFn: () => cleanJobMetadata(job!.id, selected),
    onSuccess: (data) => {
      setResult(data);
      setErrorMsg(null);
      setConfirmOpen(false);
      void queryClient.invalidateQueries({ queryKey: ['job', job?.id] });
    },
    onError: (err) => {
      setConfirmOpen(false);
      if (err instanceof ApiClientError) {
        setErrorMsg(`${err.message} (${err.hint})`);
      } else {
        setErrorMsg('Privacy cleanup failed verification.');
      }
    },
  });

  if (!job || job.status !== 'completed') {
    return (
      <Card title="Privacy Cleanup" subtitle="Explicit allowlist · Original never modified">
        <p style={{ margin: 0, color: 'var(--muted)' }}>
          Complete an inspection to clean allowlisted personal metadata into a verified copy.
        </p>
      </Card>
    );
  }

  const hasC2pa = Boolean(job.c2pa?.manifest_present);

  const toggleCategory = (cat: CleanCategory) => {
    setSelected((prev) =>
      prev.includes(cat) ? prev.filter((item) => item !== cat) : [...prev, cat],
    );
  };

  return (
    <Card
      title="Privacy Cleanup"
      subtitle="Removes only allowlisted personal tags; preserves all AI provenance"
    >
      <div style={{ display: 'grid', gap: 12 }}>
        {hasC2pa ? (
          <div className="honest-notice" role="status">
            <strong>Cleanup disabled (C2PA manifest present):</strong> Editing metadata on a
            C2PA-signed file breaks its cryptographic signature.
          </div>
        ) : (
          <>
            <div style={{ display: 'grid', gap: 8 }}>
              {CATEGORY_OPTIONS.map((opt) => (
                <label
                  key={opt.id}
                  style={{
                    display: 'flex',
                    alignItems: 'flex-start',
                    gap: 8,
                    cursor: 'pointer',
                    fontSize: 13,
                  }}
                >
                  <input
                    type="checkbox"
                    checked={selected.includes(opt.id)}
                    onChange={() => toggleCategory(opt.id)}
                  />
                  <span>
                    <strong>{opt.label}</strong>
                    <div style={{ fontSize: 12, color: 'var(--muted)' }}>{opt.detail}</div>
                  </span>
                </label>
              ))}
            </div>

            <Button
              variant="primary"
              disabled={selected.length === 0 || cleanMutation.isPending}
              onClick={() => setConfirmOpen(true)}
            >
              <Sparkles size={15} aria-hidden="true" />
              <span>{cleanMutation.isPending ? 'Verifying cleanup...' : 'Clean selected metadata'}</span>
            </Button>
          </>
        )}

        {errorMsg && (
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
            {errorMsg}
          </div>
        )}

        {result && (
          <div style={{ display: 'grid', gap: 10 }}>
            <div
              style={{
                padding: '10px 12px',
                borderRadius: 9,
                background: 'var(--success-soft)',
                color: 'var(--success)',
                fontSize: 12.5,
                display: 'flex',
                alignItems: 'center',
                gap: 8,
              }}
            >
              <ShieldCheck size={16} aria-hidden="true" />
              <span>
                Verified copy created. Removed {result.removed_tags.length} tag(s); preserved{' '}
                {result.preserved_evidence_count} AI evidence item(s).
              </span>
            </div>

            <div className="mono" style={{ fontSize: 11.5, color: 'var(--muted)', wordBreak: 'break-all' }}>
              Output SHA-256: {result.output_sha256}
            </div>

            <TagDiff diff={result.diff} />

            <a href={result.download_url} download className="btn btn-primary">
              <Download size={15} aria-hidden="true" />
              <span>Download cleaned file</span>
            </a>
          </div>
        )}
      </div>

      <Modal
        open={confirmOpen}
        title="Confirm privacy cleanup"
        onClose={() => setConfirmOpen(false)}
      >
        <p style={{ marginTop: 0 }}>
          Create a new copy of <strong className="mono">{job.filename}</strong> with only{' '}
          <span className="mono">{selected.join(', ')}</span> removed? Your original file will not be
          modified, and AI provenance will be verified before download.
        </p>
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
          <Button onClick={() => setConfirmOpen(false)}>Cancel</Button>
          <Button
            variant="primary"
            disabled={cleanMutation.isPending}
            onClick={() => cleanMutation.mutate()}
          >
            {cleanMutation.isPending ? 'Cleaning...' : 'Run verified cleanup'}
          </Button>
        </div>
      </Modal>
    </Card>
  );
}
