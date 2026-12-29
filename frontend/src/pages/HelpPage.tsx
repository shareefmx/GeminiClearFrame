import { Card } from '../components/Card';

export function HelpPage() {
  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">Help</h1>
          <p className="page-description">
            How provenance inspection works, verdict definitions, privacy cleanup, and detection limits.
          </p>
        </div>
      </div>

      <div className="two-col-grid">
        <Card title="How Media Inspection Works">
          <p style={{ marginTop: 0 }}>
            Every uploaded file is validated by content magic bytes, hashed with SHA-256, and scanned
            locally through C2PA manifest verification, ExifTool (EXIF/IPTC/XMP), PNG chunk decoding,
            <code>ffprobe</code> video container inspection, and read-only bottom-right visible
            watermark template matching.
          </p>
          <p style={{ marginBottom: 0, color: 'var(--muted)' }}>
            No media leaves your machine and original files are never modified.
          </p>
        </Card>

        <Card title="Why No Markers Does Not Mean Human-Made">
          <div className="honest-notice">
            No AI markers found. This does not prove that the file is not AI-generated.
          </div>
          <p style={{ marginBottom: 0, color: 'var(--muted)' }}>
            Social platforms, messaging apps, screenshots, and re-encoding commonly strip metadata
            and C2PA manifests, and many generators embed no standard provenance tags.
          </p>
        </Card>

        <Card title="C2PA vs. EXIF / XMP / IPTC">
          <p style={{ marginTop: 0 }}>
            <strong>C2PA (Content Credentials):</strong> Cryptographically signed assertions linking a
            file&apos;s hash to its creator or editing actions. Valid C2PA evidence is shown as{' '}
            <strong>Signed</strong>. If bytes or signatures are altered, ProvenanceDesk reports{' '}
            <strong>Could not verify</strong>.
          </p>
          <p style={{ marginBottom: 0 }}>
            <strong>EXIF, XMP, IPTC, PNG chunks, &amp; container tags:</strong> Standard metadata
            fields such as IPTC <code>DigitalSourceType</code> or generator parameters. These are{' '}
            <strong>Unsigned</strong>—anyone can edit, forge, or remove them.
          </p>
        </Card>

        <Card title="Verdict Meanings">
          <ul style={{ margin: 0, paddingLeft: 18, display: 'grid', gap: 6 }}>
            <li>
              <strong>Could not verify:</strong> C2PA manifest is present, but validation failed or
              tampering was detected. Claims found are still displayed.
            </li>
            <li>
              <strong>AI generated:</strong> C2PA or IPTC <code>trainedAlgorithmicMedia</code>, PNG
              generator parameters, or explicit AI generator tags.
            </li>
            <li>
              <strong>AI edited:</strong> <code>compositeWithTrainedAlgorithmicMedia</code> or signed
              AI editing actions.
            </li>
            <li>
              <strong>Likely AI generated (visible watermark):</strong> Unsigned bottom-right
              template match for Gemini or Veo when stronger provenance is absent.
            </li>
            <li>
              <strong>No AI markers found:</strong> No supported markers detected; never a guarantee of
              human origin.
            </li>
          </ul>
        </Card>

        <Card title="How Privacy Cleanup Works">
          <p style={{ margin: 0 }}>
            Cleanup writes a brand-new copy and strips only an explicit allowlist of GPS coordinates,
            camera/device serial numbers, and owner name/contact tags. Files with any C2PA manifest
            are rejected with <code>409 Conflict</code> because modifying a C2PA file invalidates its
            signature. After stripping, ProvenanceDesk re-reads both files and deletes the copy if any
            AI provenance differs.
          </p>
        </Card>

        <Card title="Detection Limitations">
          <p style={{ margin: 0, color: 'var(--muted)' }}>
            ProvenanceDesk does not attempt statistical AI pixel classifiers (which suffer high false
            positives) and does not detect or remove invisible watermarks such as SynthID.
          </p>
        </Card>
      </div>
    </>
  );
}
