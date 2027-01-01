import { ExternalLink, Shield } from 'lucide-react';
import type { HealthResponse } from '../types';

export function AboutPage({ health }: { health: HealthResponse | null }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <div className="card" style={{ textAlign: 'center', padding: '32px 24px' }}>
        <img
          src="/logo.png"
          alt="GeminiClearFrame Logo"
          style={{ width: 76, height: 76, objectFit: 'contain', marginBottom: 12 }}
        />
        <h2 className="page-title">GeminiClearFrame {health ? `v${health.version}` : 'v0.1.0'}</h2>
        <p className="page-desc" style={{ maxWidth: 640, margin: '8px auto 16px' }}>
          Clean frames. Crisp resolution. A local, offline-first desktop media editing studio for
          authorized visible corner watermark restoration, pixel enhancement, 4K scaling, and AI
          provenance inspection.
        </p>
        <div className="btn-row" style={{ justifyContent: 'center' }}>
          <a
            className="btn"
            href="https://github.com/shareefmx/GeminiClearFrame"
            target="_blank"
            rel="noreferrer"
          >
            GitHub Repository
            <ExternalLink size={13} />
          </a>
          <a
            className="btn"
            href="https://shareefmottath.tech"
            target="_blank"
            rel="noreferrer"
          >
            Muhammed Shareef M
            <ExternalLink size={13} />
          </a>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 8 }}>
            Architecture &amp; Privacy
          </h3>
          <ul style={{ margin: 0, paddingLeft: 18, lineHeight: 1.7 }}>
            <li>100% localhost-bound FastAPI backend with Origin, Host &amp; CSRF guards.</li>
            <li>Zero Node.js required at runtime — prebuilt React UI served directly by Python.</li>
            <li>Pinned binary engines verified via SHA-256 and Zip-Slip checks before execution.</li>
            <li>SQLite WAL job persistence with bounded worker pools and real process cancellation.</li>
          </ul>
        </div>

        <div className="card">
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
            <Shield size={16} className="text-accent" />
            <h3 className="card-title">Responsible Use &amp; Attribution</h3>
          </div>
          <ul style={{ margin: 0, paddingLeft: 18, lineHeight: 1.7 }}>
            <li>Process only images and videos you created or have explicit permission to edit.</li>
            <li>Invisible AI provenance signals such as SynthID are never altered or removed.</li>
            <li>
              Watermark engines powered by{' '}
              <span className="mono">allenk/GeminiWatermarkTool</span> (MIT License) alongside our
              modular Python/OpenCV restoration &amp; FFmpeg media pipelines.
            </li>
            <li>Licensed under the MIT License © 2026 Muhammed Shareef M.</li>
          </ul>
        </div>
      </div>
    </div>
  );
}
