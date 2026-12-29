import { Lock, ShieldAlert } from 'lucide-react';
import { useState } from 'react';
import type { JobDetail } from '../lib/schemas';
import { Button } from './Button';
import { Card } from './Card';

export function EvidenceList({ job }: { job: JobDetail | null }) {
  const [showRawTags, setShowRawTags] = useState(false);

  if (!job) {
    return (
      <Card title="Evidence & Metadata" subtitle="Signed and unsigned provenance items">
        <p style={{ margin: 0, color: 'var(--muted)' }}>
          Upload an image or video to view extracted C2PA assertions, IPTC/XMP/EXIF fields, PNG
          generator parameters, and container tags.
        </p>
      </Card>
    );
  }

  const metadataEntries = Object.entries(job.metadata ?? {});

  return (
    <Card
      title="Evidence & Metadata"
      subtitle={`${job.evidence.length} provenance item(s) · ${metadataEntries.length} tag(s)`}
    >
      <div style={{ display: 'grid', gap: 14 }}>
        {job.c2pa && (
          <div
            style={{
              padding: 12,
              borderRadius: 10,
              border: '1px solid var(--border)',
              background: 'var(--surface-soft)',
              fontSize: 12.5,
              display: 'grid',
              gap: 4,
            }}
          >
            <strong>C2PA Credential Summary</strong>
            <div>
              Present: <span className="mono">{String(job.c2pa.manifest_present)}</span> · Valid:{' '}
              <span className="mono">{String(job.c2pa.manifest_valid)}</span> · Trusted root:{' '}
              <span className="mono">{String(job.c2pa.signature_trusted)}</span>
            </div>
            {job.c2pa.claim_generator && (
              <div>
                Generator: <span className="mono">{job.c2pa.claim_generator}</span>
              </div>
            )}
            {(job.c2pa.issuer || job.c2pa.common_name) && (
              <div>
                Signer:{' '}
                <span className="mono">
                  {[job.c2pa.issuer, job.c2pa.common_name].filter(Boolean).join(' / ')}
                </span>
              </div>
            )}
          </div>
        )}

        {job.evidence.length === 0 ? (
          <div className="honest-notice">
            No AI markers found. This does not prove that the file is not AI-generated.
          </div>
        ) : (
          <ul style={{ listStyle: 'none', margin: 0, padding: 0, display: 'grid', gap: 10 }}>
            {job.evidence.map((item, idx) => (
              <li
                key={`${item.source}-${item.field}-${idx}`}
                style={{
                  border: '1px solid var(--border)',
                  borderRadius: 10,
                  padding: 11,
                  display: 'grid',
                  gap: 6,
                }}
              >
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 8,
                    flexWrap: 'wrap',
                  }}
                >
                  <span className="badge badge-neutral mono">{item.source}</span>
                  {item.strength === 'signed' ? (
                    <span className="badge badge-success">
                      <Lock size={12} aria-hidden="true" />
                      <span>Signed</span>
                    </span>
                  ) : (
                    <span className="badge badge-warning">
                      <ShieldAlert size={12} aria-hidden="true" />
                      <span>Unsigned (editable by anyone)</span>
                    </span>
                  )}
                </div>
                <div style={{ fontWeight: 600, fontSize: 12.5 }} className="mono">
                  {item.field}
                </div>
                <div style={{ fontSize: 12.5, color: 'var(--muted)', wordBreak: 'break-word' }}>
                  {item.value}
                </div>
              </li>
            ))}
          </ul>
        )}

        {metadataEntries.length > 0 && (
          <div style={{ display: 'grid', gap: 8 }}>
            <Button onClick={() => setShowRawTags((prev) => !prev)}>
              {showRawTags
                ? `Hide extracted metadata (${metadataEntries.length})`
                : `Show extracted metadata (${metadataEntries.length})`}
            </Button>

            {showRawTags && (
              <div
                style={{
                  maxHeight: 260,
                  overflowY: 'auto',
                  border: '1px solid var(--border)',
                  borderRadius: 10,
                  padding: 10,
                  fontSize: 12,
                }}
              >
                <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                  <tbody>
                    {metadataEntries.map(([key, val]) => (
                      <tr key={key} style={{ borderBottom: '1px solid var(--border)' }}>
                        <td
                          className="mono"
                          style={{ padding: '5px 6px', fontWeight: 600, verticalAlign: 'top' }}
                        >
                          {key}
                        </td>
                        <td
                          className="mono"
                          style={{
                            padding: '5px 6px',
                            color: 'var(--muted)',
                            wordBreak: 'break-word',
                          }}
                        >
                          {typeof val === 'string' ? val : JSON.stringify(val)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}
