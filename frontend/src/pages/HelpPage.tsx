import { Card } from '../components/Card';

export function HelpPage() {
  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">Help &amp; Documentation</h1>
          <p className="page-description">
            How MediaLens inspects media, verifies provenance, protects privacy, and credits reference architectures.
          </p>
        </div>
      </div>

      <div className="two-col-grid">
        <Card title="How MediaLens Works">
          <p style={{ marginTop: 0 }}>
            Every uploaded file is validated by content magic bytes, hashed with SHA-256, and scanned
            locally through C2PA Content Credentials verification, ExifTool (EXIF/IPTC/XMP/ICC), PNG
            text chunk decoding, <code>ffprobe</code> video stream analysis, and read-only 3-stage
            bottom-right watermark detection.
          </p>
          <p style={{ marginBottom: 0, color: 'var(--muted)' }}>
            No media leaves your machine and original uploads are never modified.
          </p>
        </Card>

        <Card title="Honest AI Detection Limits">
          <div className="honest-notice">
            No AI markers found. This does not prove that the file is not AI-generated.
          </div>
          <p style={{ marginBottom: 0, color: 'var(--muted)' }}>
            MediaLens never runs opaque pixel classifiers or fabricates confidence scores. Invisible
            watermarks such as SynthID cannot be verified locally without proprietary keys.
          </p>
        </Card>

        <Card title="Read-Only Image Watermark Analysis">
          <p style={{ marginTop: 0 }}>
            MediaLens inspects bottom-right image regions using three-stage Normalized Cross-Correlation
            (Spatial NCC, Gradient NCC, and Variance Analysis) across V2 and V1 corner profiles.
          </p>
          <p style={{ marginBottom: 0, color: 'var(--muted)' }}>
            Analysis is strictly read-only and never modifies pixels or strips visible or invisible
            attribution watermarks.
          </p>
        </Card>

        <Card title="Read-Only Video Timeline Probe">
          <p style={{ marginTop: 0 }}>
            Video inspection uses FFprobe for stream metadata and extracts up to 12 evenly spaced
            keyframes across the timeline for bottom-right pattern analysis.
          </p>
          <p style={{ marginBottom: 0, color: 'var(--muted)' }}>
            All video checks run in <code>video_adapter.py</code> without re-encoding, altering frames,
            or modifying invisible watermarks such as SynthID.
          </p>
        </Card>

        <Card title="Privacy Cleanup Guarantees">
          <p style={{ margin: 0 }}>
            Privacy Cleanup removes only allowlisted GPS coordinates, device/camera serials, owner
            name/contact info, and non-AI personal comments into a separate copy. Any file carrying
            a C2PA manifest is rejected with <code>409 Conflict</code>, and outputs failing
            re-read provenance verification are deleted automatically.
          </p>
        </Card>

        <Card title="Verdict Definitions">
          <ul style={{ margin: 0, paddingLeft: 18, display: 'grid', gap: 6 }}>
            <li><strong>AI generated:</strong> Valid C2PA or IPTC <code>trainedAlgorithmicMedia</code>, PNG generator params, or explicit AI tags.</li>
            <li><strong>AI edited:</strong> <code>compositeWithTrainedAlgorithmicMedia</code> or signed AI editing actions.</li>
            <li><strong>Likely AI generated:</strong> Unsigned visible Gemini/Veo corner watermark only.</li>
            <li><strong>Could not verify:</strong> C2PA manifest present, but signature/hash validation failed.</li>
            <li><strong>No AI markers found:</strong> No supported markers detected; not proof of human origin.</li>
          </ul>
        </Card>
      </div>
    </>
  );
}
