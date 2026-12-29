import { Card } from '../components/Card';

export function HelpPage() {
  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">Help</h1>
          <p className="page-description">
            Understanding verdicts, cryptographic strength, and detection limits.
          </p>
        </div>
      </div>

      <Card title="Verdict Meanings & Detection Limits">
        <div style={{ display: 'grid', gap: 12 }}>
          <div className="honest-notice">
            <strong>No AI markers found:</strong> No AI markers found. This does not prove that the file
            is not AI-generated. Metadata can be stripped, re-encoded, or omitted by tools.
          </div>
          <p style={{ margin: 0 }}>
            <strong>Could not verify:</strong> A C2PA manifest was found, but signature or hash
            validation failed or appeared tampered with. Claims are still listed for inspection.
          </p>
          <p style={{ margin: 0 }}>
            <strong>AI generated / AI edited:</strong> Based on C2PA assertions, IPTC{' '}
            <code>DigitalSourceType</code>, or recognized generator parameters in PNG text chunks.
          </p>
          <p style={{ margin: 0 }}>
            <strong>Likely AI generated (visible watermark):</strong> Unsigned template match of a
            visible Gemini or Veo corner mark when no stronger provenance evidence exists.
          </p>
        </div>
      </Card>
    </>
  );
}
