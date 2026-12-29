# MediaLens

*Understand Your Media. Protect Your Privacy. Preserve Its Provenance.*

**MediaLens** (transformed from the ProvLog / ProvenanceDesk codebase in `shareefmx/ProvLog`) is a local-first AI media provenance, visible watermark, metadata forensics, and safe privacy-cleanup workbench.

All inspection and metadata cleanup execute locally on your machine — uploaded files are never transmitted to external cloud APIs.

---

## Core Capabilities

- **Image Analyzer (`ImageAnalyzerPage`)**:
  - Magic-byte validation for JPEG, PNG, WebP, TIFF, BMP, and HEIC (25 MB limit).
  - Extracts dimensions, aspect ratio, color space, bit depth, EXIF/XMP/IPTC, PNG generator text chunks (A1111, ComfyUI, NovelAI, Draw Things), and C2PA Content Credentials.
  - Read-only bottom-right corner inspection powered by an original MIT-attributed Python/OpenCV adapter inspired by `allenk/GeminiWatermarkTool` (3-stage Spatial NCC + Sobel Gradient NCC + Variance Analysis across V2 Gemini 3.5+, V1 Legacy, and Veo patterns), with interactive zoom/pan/fullscreen and highlight overlay toggle.
- **Video Analyzer (`VideoAnalyzerPage`)**:
  - Magic-byte validation for MP4, MOV, MKV, WEBM, and AVI (500 MB limit).
  - FFprobe stream, codec, bitrate, duration, FPS, audio, and container tag analysis.
  - Samples up to 12 keyframes with FFmpeg, runs read-only corner watermark scoring per frame, and presents an interactive timeline player synced to sampled frames.
- **AI Detection Engine (`AIDetectionPage`)**:
  - Pure, priority-ordered verdict engine distinguishing cryptographically signed C2PA manifests from unsigned metadata and visual corner watermarks (`could_not_verify`, `ai_generated`, `ai_edited`, `likely_ai_generated`, `no_markers_found`).
  - Explicitly states that absence of markers does **not** prove media was human-made and notes that invisible watermarks such as Google SynthID are not detected.
- **Metadata Inspector (`MetadataInspectorPage`)**:
  - Structured sections for EXIF, IPTC, XMP, ICC, GPS, video streams/container tags, and C2PA claims, plus searchable metadata tables, raw JSON inspector, and JSON + CSV report export.
- **Privacy Cleanup (`PrivacyCleanupPage`)**:
  - Allowlist-only removal of personal `gps`, `serial`, `owner`, and non-AI `comments` into a separate copied output (`cleaned_<filename>`).
  - Blocks (`HTTP 409`) C2PA-signed files to preserve cryptographic validity, and automatically re-reads both original and output files to verify AI provenance is byte-for-byte identical in extracted evidence before allowing download.
- **Batch Processing, History & Live Logs**:
  - SQLite-backed multi-file batch jobs with pause, resume, cancel, and retry (`batches` API).
  - Searchable, sortable, paginated history with non-destructive record deletion by default.
  - Real-time SSE log console streaming actual backend events (`GET /api/logs/stream` & `/api/jobs/{id}/events`).

---

## Verdicts at a Glance

| Verdict | Meaning | Strength / Basis |
|---|---|---|
| **Could not verify** | C2PA manifest present, but cryptographic signature/validation failed or appears tampered | Displays safely extracted claims alongside verification error |
| **AI generated** | C2PA generative assertion, IPTC `trainedAlgorithmicMedia`, or recognized PNG generator parameters | Signed (C2PA) or Unsigned (IPTC/PNG/XMP) |
| **AI edited** | IPTC `compositeWithTrainedAlgorithmicMedia` or AI-editing C2PA assertions | Signed or Unsigned |
| **Likely AI generated** | Visible Gemini or Veo corner pattern matched, with no stronger provenance metadata | **Unsigned** visual indicator only |
| **No AI markers found** | No supported markers detected. **Does not prove the file is not AI-generated** | Absence of evidence |

---

## Quick Start (One CLI Command — Anywhere in Terminal)

Install the global `medialens` CLI command once (symlinks `start.sh` into `~/.local/bin/medialens`):

```bash
git clone https://github.com/shareefmx/ProvLog.git
cd ProvLog
./scripts/install-cli.sh
```

Then start both the **FastAPI backend** and **Vite frontend** with a single command from **any directory** in your terminal:

```bash
medialens
```

Or run directly from the repository root without installing globally:

```bash
./start.sh
```

What `medialens` does automatically:
- Applies SQLite Alembic migrations (`alembic upgrade head`).
- Starts the FastAPI backend and Vite frontend together (picking free ports if `8000` or `5173` are already in use).
- Opens `http://127.0.0.1:5173` in your default browser (use `medialens --no-open` to skip opening a tab).
- Stops both backend and frontend cleanly when you press `Ctrl+C`.

CLI options:
- `medialens` — start backend + frontend and open the web UI
- `medialens --no-open` — start both services without opening a browser
- `medialens --backend-port <PORT>` / `medialens --frontend-port <PORT>` — override default ports (`8000` / `5173`)
- `medialens install` — install/refresh `~/.local/bin/medialens`
- `medialens --help` — show CLI usage

## Quick Start (Docker Compose)

```bash
git clone https://github.com/shareefmx/ProvLog.git
cd ProvLog
docker compose up --build
```

Open **http://127.0.0.1:8080** in your browser. See [INSTALLATION.md](INSTALLATION.md) for native macOS, Linux, and Windows instructions.

---

## Documentation

- [Installation Guide](INSTALLATION.md) (macOS, Linux, Windows, Docker Compose)
- [Architecture Overview](ARCHITECTURE.md)
- [API Documentation](API_DOCUMENTATION.md)
- [Privacy & Provenance Policy](PRIVACY.md)
- [Security Controls & Limitations](SECURITY.md)
- [Reference Repository Analysis](REPOSITORY_ANALYSIS.md) (attribution for `allenk/GeminiWatermarkTool` and `allenk/VeoWatermarkRemover`)
- [Project Audit](PROJECT_AUDIT.md) & [Migration Plan](MIGRATION_PLAN.md)
- [Progress Log](PROGRESS.md)

---

## Development & Verification Commands

```bash
# Backend checks
cd backend
ruff format --check app tests
ruff check app tests
mypy app --ignore-missing-imports
pytest -v

# Frontend checks
cd frontend
npm run lint
npm run typecheck
npm test
npm run build
npm run test:e2e
```

---

## Limits & Honest Disclaimers

- **No SynthID / invisible watermark detection:** MediaLens inspects metadata, C2PA manifests, and corner visual overlays only.
- **Unsigned metadata is editable:** EXIF, IPTC, XMP, PNG chunks, and visual overlays can be stripped or forged by external tools.
- **Local-only security posture:** Designed for localhost execution. Do not expose publicly without placing MediaLens behind HTTPS and authentication.
- **Provenance preservation:** MediaLens never strips or alters C2PA manifests, AI-related tags, or visible/invisible AI watermarks.
