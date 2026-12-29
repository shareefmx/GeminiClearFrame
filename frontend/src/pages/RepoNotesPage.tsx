import { Card } from '../components/Card';

export function RepoNotesPage() {
  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">Repo Notes</h1>
          <p className="page-description">
            Read-only architectural notes on visible watermark research repositories. Neither tool is integrated.
          </p>
        </div>
      </div>

      <div className="two-col-grid">
        <Card
          title="allenk/GeminiWatermarkTool"
          subtitle="Visible Gemini image watermark analysis (not integrated)"
        >
          <p style={{ marginTop: 0 }}>
            <code>GeminiWatermarkTool</code> is a C++ utility that reverses alpha-blending on Gemini&apos;s
            visible corner watermark in images when the blended overlay profile is known.
          </p>
          <p style={{ marginBottom: 0, color: 'var(--muted)' }}>
            ProvenanceDesk does <strong>not</strong> integrate watermark removal. It performs read-only
            template matching in the bottom-right region solely to surface an unsigned visual cue.
          </p>
        </Card>

        <Card
          title="allenk/VeoWatermarkRemover"
          subtitle="Visible Veo video watermark analysis (not integrated)"
        >
          <p style={{ marginTop: 0 }}>
            <code>VeoWatermarkRemover</code> applies a corresponding visible-mark removal technique to
            sampled frames in Veo-generated videos.
          </p>
          <p style={{ marginBottom: 0, color: 'var(--muted)' }}>
            Crucially, removing a visible corner mark does <strong>not</strong> remove SynthID or other
            invisible watermarks, and ProvenanceDesk never strips or alters any watermark pixels.
          </p>
        </Card>
      </div>
    </>
  );
}
