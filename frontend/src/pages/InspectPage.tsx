import { Card } from '../components/Card';

export function InspectPage() {
  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">Inspect</h1>
          <p className="page-description">
            Upload JPG, PNG, WebP, MP4, or MOV files locally to inspect provenance markers and run verified privacy cleanup.
          </p>
        </div>
      </div>

      <div className="three-col-grid">
        <Card title="Upload" subtitle="Images up to 25 MB · Videos up to 500 MB">
          <p style={{ margin: 0, color: 'var(--muted)' }}>
            Interactive dropzone and upload pipeline will be enabled in Phase 2 &amp; Phase 4.
          </p>
        </Card>
        <Card title="Preview & Verdict" subtitle="Read-only preview with optional watermark overlay">
          <div className="honest-notice">
            No AI markers found. This does not prove that the file is not AI-generated.
          </div>
        </Card>
        <Card title="Evidence & Cleanup" subtitle="Signed vs. unsigned evidence and verified tag removal">
          <p style={{ margin: 0, color: 'var(--muted)' }}>
            Evidence breakdown, JSON report export, and verified privacy cleanup appear after inspection.
          </p>
        </Card>
      </div>
    </>
  );
}
