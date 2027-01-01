import { X } from 'lucide-react';

interface HelpModalProps {
  open: boolean;
  onClose: () => void;
}

export function HelpModal({ open, onClose }: HelpModalProps) {
  if (!open) return null;
  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={onClose}>
      <div className="modal-card modal-lg" onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <img src="/logo.png" alt="GeminiClearFrame" style={{ width: 24, height: 24 }} />
            <h3 className="modal-title">Studio Guide &amp; Reference</h3>
          </div>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close help">
            <X size={16} />
          </button>
        </div>

        <div className="grid-2">
          <div className="notice-box">
            <strong>Supported Formats</strong>
            <ul style={{ margin: '6px 0 0', paddingLeft: 18 }}>
              <li>Images: JPG, JPEG, PNG, WebP, BMP (up to 100 MB)</li>
              <li>Videos: MP4, MOV, MKV (up to 2 GB, audio preserved)</li>
            </ul>
          </div>
          <div className="notice-box">
            <strong>Resolution Engine &amp; Honesty</strong>
            <p style={{ margin: '6px 0 0' }}>
              Scaling to 1080p, 2K, or 2160p 4K uses high-quality Lanczos interpolation plus
              local clarity filters. It does not invent genuine AI super-resolution detail.
            </p>
          </div>
          <div className="notice-box">
            <strong>Watermark Detection &amp; Gating</strong>
            <p style={{ margin: '6px 0 0' }}>
              Visible corner marks are scored against a confidence threshold. Low-confidence or
              uncertain regions are never silently modified and are reported as Skipped.
            </p>
          </div>
          <div className="notice-box">
            <strong>AI Provenance &amp; C2PA Safety</strong>
            <p style={{ margin: '6px 0 0' }}>
              Invisible signals (such as SynthID) remain untouched. C2PA Content Credentials are
              flagged before edits or selective metadata removal that would invalidate signatures.
            </p>
          </div>
        </div>

        <div className="notice-box">
          <strong>CLI Quick Commands</strong>
          <div className="mono" style={{ marginTop: 6, fontSize: 12 }}>
            geminiclearframe · geminiclearframe doctor · geminiclearframe setup --force ·
            geminiclearframe stop
          </div>
        </div>
      </div>
    </div>
  );
}
