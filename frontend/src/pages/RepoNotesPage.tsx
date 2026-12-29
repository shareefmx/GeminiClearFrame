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
            <code>allenk/GeminiWatermarkTool</code> is a C++ utility that reverses alpha-blending on
            Gemini&apos;s visible corner star watermark in still images when the watermark alpha mask
            is known.
          </p>
          <p style={{ marginBottom: 0, color: 'var(--muted)' }}>
            ProvenanceDesk does <strong>not</strong> integrate watermark removal and never modifies
            pixels. It only performs read-only template matching in the bottom-right corner to report
            an unsigned visual cue.
          </p>
        </Card>

        <Card
          title="allenk/VeoWatermarkRemover"
          subtitle="Visible Veo video watermark analysis (not integrated)"
        >
          <p style={{ marginTop: 0 }}>
            <code>allenk/VeoWatermarkRemover</code> is the video counterpart applying visible corner
            mark removal across video frames.
          </p>
          <p style={{ marginBottom: 0, color: 'var(--muted)' }}>
            <strong>Important:</strong> Neither tool removes invisible watermarks such as{' '}
            <strong>SynthID</strong>, which are embedded imperceptibly across frequency/spatial
            domains rather than as a corner overlay. ProvenanceDesk strictly preserves all visible
            and invisible watermarks.
          </p>
        </Card>
      </div>

      <Card title="Visible Detection vs. Invisible Watermarks">
        <p style={{ margin: 0, color: 'var(--muted)' }}>
          Visible watermark detection checks only the bottom-right region of images and sampled
          video frames. A visible corner mark is unsigned evidence that can be cropped or obscured,
          while invisible watermarking (such as SynthID) operates independently and requires proprietary
          verification keys not bundled in open-source local inspectors.
        </p>
      </Card>
    </>
  );
}
