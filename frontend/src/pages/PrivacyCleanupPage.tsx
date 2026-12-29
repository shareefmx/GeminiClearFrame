import { useQuery } from '@tanstack/react-query';
import { Card } from '../components/Card';
import { Dropzone } from '../components/Dropzone';
import { CleanupPanel } from '../features/cleanup/CleanupPanel';
import { useInspectionJob } from '../features/inspect/useInspectionJob';
import { fetchPrivacyPreview } from '../lib/api';

export function PrivacyCleanupPage() {
  const { activeJobId, job, uploading, uploadError, uploadSingle } =
    useInspectionJob('privacy_cleanup');

  const previewQuery = useQuery({
    queryKey: ['privacy-preview', activeJobId],
    queryFn: () => fetchPrivacyPreview(activeJobId!),
    enabled: Boolean(activeJobId && job?.status === 'completed'),
  });

  const preview = previewQuery.data;

  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">Privacy Cleanup</h1>
          <p className="page-description">
            Inspect eligible personal metadata, strip allowlisted fields into a new copy, and verify all AI provenance stays intact.
          </p>
        </div>
      </div>

      <div className="two-col-grid">
        <div style={{ display: 'grid', gap: 16 }}>
          <Card title="1. Select or Upload Media" subtitle="Original uploads are never overwritten">
            <Dropzone onFileSelected={(f) => void uploadSingle(f)} disabled={uploading} />
            {uploadError && (
              <div role="alert" style={{ marginTop: 10, padding: 10, borderRadius: 9, background: 'var(--danger-soft)', color: 'var(--danger)' }}>
                {uploadError}
              </div>
            )}
          </Card>

          <Card title="2. Personal & Protected Field Inspection" subtitle="Pre-cleanup field audit">
            {!job ? (
              <p style={{ margin: 0, color: 'var(--muted)' }}>
                Upload a file or open one from Processing History to audit removable vs. protected fields.
              </p>
            ) : previewQuery.isLoading ? (
              <p style={{ margin: 0, color: 'var(--muted)' }}>Scanning metadata fields...</p>
            ) : preview ? (
              <div style={{ display: 'grid', gap: 12, fontSize: 12.5 }}>
                <div>
                  <strong>Eligible for selective cleanup:</strong>{' '}
                  <span className="mono">{preview.eligible ? 'Yes' : 'No (C2PA protected)'}</span>
                  {preview.reason && (
                    <div className="honest-notice" style={{ marginTop: 6 }}>
                      {preview.reason}
                    </div>
                  )}
                </div>

                <div>
                  <strong>Detected removable personal fields ({preview.removable_fields.length}):</strong>
                  {preview.removable_fields.length === 0 ? (
                    <p style={{ margin: '4px 0 0', color: 'var(--muted)' }}>
                      No allowlisted GPS, serial, owner, or comment tags detected.
                    </p>
                  ) : (
                    <ul style={{ margin: '6px 0 0', paddingLeft: 18, display: 'grid', gap: 4 }}>
                      {preview.removable_fields.map((f) => (
                        <li key={f.tag}>
                          <span className="mono" style={{ fontWeight: 600 }}>{f.tag}</span> ({f.category}):{' '}
                          <span className="mono" style={{ color: 'var(--muted)' }}>{f.value}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div>
                  <strong>Protected provenance fields ({preview.protected_fields.length}):</strong>
                  {preview.protected_fields.length === 0 ? (
                    <p style={{ margin: '4px 0 0', color: 'var(--muted)' }}>
                      No AI provenance fields detected (SynthID/invisible marks, if any, are never modified).
                    </p>
                  ) : (
                    <ul style={{ margin: '6px 0 0', paddingLeft: 18, display: 'grid', gap: 4 }}>
                      {preview.protected_fields.map((item) => (
                        <li key={item} className="mono">
                          {item}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            ) : null}
          </Card>
        </div>

        <CleanupPanel job={job} />
      </div>
    </>
  );
}
