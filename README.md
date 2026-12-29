# ProvenanceDesk — Media Inspector (`ProvLog`)

ProvenanceDesk is a local-first web application that inspects images and videos for AI-generation provenance markers, explains the cryptographic and metadata evidence behind each verdict, highlights visible Gemini/Veo corner marks in read-only mode, and removes selected personal metadata into a verified separate copy.

## Non-Negotiable Principles

1. **Provenance Preservation:** Never remove, edit, or hide C2PA manifests, IPTC `DigitalSourceType`, AI-related XMP/EXIF/container tags, PNG generator parameters, or visible/invisible watermarks (including SynthID).
2. **Original File Protection:** Original uploaded files are never overwritten. Privacy cleanup writes a new copy, re-reads both files to verify AI evidence is unchanged, and deletes the output copy if verification fails.
3. **Honest Detection:** Absence of AI markers is **never** proof that a file is human-made. Every no-marker verdict and report states: *"No AI markers found. This does not prove that the file is not AI-generated."*
4. **Local Processing:** Uploaded media is processed locally and is never sent to external AI APIs.

## Supported Media & Detection Signals

- **Formats (validated by magic bytes):** JPG/JPEG (≤ 25 MB), PNG (≤ 25 MB), WebP (≤ 25 MB), MP4 (≤ 500 MB), MOV (≤ 500 MB).
- **C2PA (`c2pa-python`):** Reads manifest store, verifies signatures and data hashes, separates trust-list status from cryptographic integrity, and still lists extracted claims when a manifest is tampered (`Could not verify`).
- **EXIF / XMP / IPTC (`ExifTool`):** Extracts metadata including IPTC/XMP `DigitalSourceType` (`trainedAlgorithmicMedia`, `compositeWithTrainedAlgorithmicMedia`) and AI tool tags.
- **PNG Text Chunks:** Parses `tEXt`, `zTXt`, and `iTXt` chunks for generator parameters (`parameters`, `prompt`, `workflow`, `sd-metadata`, `invokeai_metadata`, `Dream`).
- **Video Containers (`ffprobe`):** Inspects format and stream tags for MP4/MOV containers.
- **Visible Watermark Detector (Read-Only):** Template matching in the bottom-right corner of images and sampled video frames (`ffmpeg` + OpenCV) for visible Gemini and Veo marks, with an interactive bounding-box toggle.

## Verdict Priority

1. `could_not_verify` — C2PA manifest present, but validation/hash check failed or tampered (claims found are still displayed).
2. `ai_generated` — Valid C2PA or IPTC `trainedAlgorithmicMedia`, PNG generator parameters, or explicit AI generator tags.
3. `ai_edited` — `compositeWithTrainedAlgorithmicMedia` or signed AI editing actions.
4. `likely_ai_generated` — Unsigned visible Gemini/Veo corner watermark detected when no stronger provenance exists.
5. `no_markers_found` — No supported AI markers found (never labeled "Real" or "Human-made").

## Architecture

- **Frontend:** React 19, TypeScript (strict), Vite, React Router, TanStack Query & Table, Zod, Lucide icons, CSS variables (light/dark).
- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy + SQLite + Alembic, `c2pa-python`, ExifTool, FFmpeg/ffprobe, OpenCV.
- **Streaming:** Server-Sent Events (`GET /api/jobs/{id}/events`) with `seq` persistence and automatic reconnect replay (`since_seq` / `Last-Event-ID`).

## Quick Start (Docker Compose)

Prerequisites: Docker and Docker Compose.

```bash
docker compose up --build
```

- Frontend UI: `http://127.0.0.1:8080`
- Backend API & health check: `http://127.0.0.1:8000/api/health`

Both services bind to `127.0.0.1` by default.

## Local Development Setup

### Prerequisites
- Python 3.12
- Node.js 22+ and npm
- `exiftool` (e.g., `brew install exiftool` on macOS, `sudo apt-get install libimage-exiftool-perl` on Debian/Ubuntu)
- `ffmpeg` / `ffprobe` (e.g., `brew install ffmpeg` or `sudo apt-get install ffmpeg`)

### Backend
```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt

cd backend
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api/*` requests to `http://127.0.0.1:8000`.

## API Endpoints (`/api`)

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/inspect` | Multipart media upload; validates magic bytes/size, starts background inspection, returns `{jobId}` |
| `GET` | `/api/jobs/{id}` | Job status, verdict, explanation, evidence, C2PA summary, metadata tags, watermark box, events |
| `GET` | `/api/jobs/{id}/events` | SSE log stream with `since_seq` / `Last-Event-ID` replay |
| `GET` | `/api/jobs/{id}/media` | Read-only stream of uploaded media for preview |
| `POST` | `/api/jobs/{id}/clean` | Verified allowlisted cleanup (`{remove: ["gps", "serial", "owner"]}`); returns `409` on C2PA files |
| `GET` | `/api/jobs/{id}/download` | Download verified cleaned copy |
| `GET` | `/api/jobs/{id}/report` | Export JSON inspection report |
| `GET` | `/api/history` | Search, filter, sort, paginate history + live SQLite stats |
| `DELETE` | `/api/jobs/{id}` | Delete database record, events, evidence, outputs, and stored files |
| `GET` | `/api/health` | Check `c2pa-python`, `exiftool`, `ffprobe`, and storage readiness |

## Testing & Verification

```bash
# Backend lint, formatting, and unit/integration tests
cd backend
ruff format --check app tests
ruff check app tests
pytest -v

# Frontend lint, typecheck, unit tests, and production build
cd frontend
npm run lint
npm run typecheck
npm test
npm run build

# End-to-End Playwright tests (requires Chromium: npx playwright install chromium)
npm run test:e2e
```

## Security Measures & Limitations

- **Magic-byte validation & size caps:** Rejects mismatched/unsupported payloads before processing; caps images at 25 MB (64 MP decompression-bomb limit) and videos at 500 MB.
- **No shell execution:** ExifTool and `ffprobe`/`ffmpeg` run strictly via argument arrays (`shell=False`) with subprocess timeouts.
- **Storage & paths:** Randomized UUID filenames inside confined upload/output directories; 24-hour automatic retention purge; React text escaping on all extracted metadata.
- **Remaining limitations:**
  - Unsigned metadata (IPTC/EXIF/XMP/PNG) and visible corner watermarks can be forged, cropped, or stripped outside ProvenanceDesk.
  - Invisible watermarks such as SynthID are neither detected nor removed.
  - The visible watermark detector uses synthetic canonical corner templates and was evaluated against synthetic marked, unmarked, compressed, and look-alike fixtures; real-world generator styles may vary across software updates.
  - `pip-audit` currently notes `CVE-2026-137940` on `pillow 13.0.0` (latest release on PyPI; no upstream fix version available yet).
