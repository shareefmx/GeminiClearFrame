import { Card } from '../components/Card';
import { Dropzone } from '../components/Dropzone';
import { EvidenceList } from '../components/EvidenceList';
import { LogTerminal } from '../components/LogTerminal';
import { VerdictBadge } from '../components/VerdictBadge';
import { useInspectionJob } from '../features/inspect/useInspectionJob';
import type { VerdictType } from '../lib/schemas';

const MEDIALENS_STATUS_LABELS: Record<VerdictType, string> = {
  ai_generated: 'AI Generation Evidence Found',
  ai_edited: 'AI Generation Evidence Found (AI-Edited / Composite)',
  could_not_verify: 'Provenance Credentials Found (Verification Failed)',
  likely_ai_generated: 'Possible AI-Related Metadata / Visual Indicator',
  no_markers_found: 'No AI Indicators Found',
};

export function AIDetectionPage() {
  const {
    activeJobId,
    job,
    uploading,
    uploadError,
    events,
    connState,
    uploadSingle,
  } = useInspectionJob('ai_detect');

  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">AI Detection</h1>
          <p className="page-description">
            Evidence-based inspection across C2PA Content Credentials, IPTC/XMP/EXIF, PNG generator parameters, and visible corner marks.
          </p>
        </div>
      </div>

      {activeJobId && (
        <LogTerminal
          events={events}
          connectionState={connState}
          jobFilename={job?.filename ?? activeJobId}
        />
      )}

      <div className="two-col-grid">
        <Card title="Analyze Media for AI Indicators" subtitle="Never fabricates AI probability scores">
          <div style={{ display: 'grid', gap: 12 }}>
            <Dropzone onFileSelected={(f) => void uploadSingle(f)} disabled={uploading} />
            {uploadError && (
              <div role="alert" style={{ padding: 10, borderRadius: 9, background: 'var(--danger-soft)', color: 'var(--danger)' }}>
                {uploadError}
              </div>
            )}
            <div className="honest-notice">
              No AI markers found. This does not prove that the media is human-created. Absence of
              C2PA or metadata is inconclusive without cryptographic provenance.
            </div>
            <div style={{ fontSize: 12.5, color: 'var(--muted)' }}>
              <strong>SynthID verification availability:</strong> Unavailable locally (requires
              proprietary Google DeepMind verification keys; MediaLens never guesses or fabricates
              SynthID results).
            </div>
          </div>
        </Card>

        <Card
          title="Detection Assessment"
          subtitle={job ? job.filename : 'Upload a file or open one from History'}
          actions={job?.verdict ? <VerdictBadge verdict={job.verdict} /> : undefined}
        >
          {!job ? (
            <p style={{ margin: 0, color: 'var(--muted)' }}>
              Upload an image or video to examine signed vs. unsigned AI provenance evidence.
            </p>
          ) : (
            <div style={{ display: 'grid', gap: 12 }}>
              <div style={{ fontWeight: 700, fontSize: 15 }}>
                {job.verdict ? MEDIALENS_STATUS_LABELS[job.verdict] : 'Inconclusive'}
              </div>
              {job.explanation && <div className="honest-notice">{job.explanation}</div>}
              <div style={{ fontSize: 12.5, color: 'var(--muted)' }}>
                Cryptographic verification:{' '}
                <span className="mono">
                  {job.c2pa?.manifest_present
                    ? job.c2pa.manifest_valid
                      ? 'Valid C2PA signature'
                      : 'Invalid / tampered C2PA signature'
                    : 'No C2PA manifest'}
                </span>
              </div>
            </div>
          )}
        </Card>
      </div>

      <EvidenceList job={job} />
    </>
  );
}
