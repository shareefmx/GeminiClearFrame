# ProvLog

See what an image or video says about where it came from.

ProvLog checks files for AI provenance markers, shows the evidence behind each verdict, highlights visible Gemini and Veo watermarks without altering pixels, logs every step live over Server-Sent Events, and removes selected personal metadata into a verified separate copy.

## Features
- **Inspect** JPG, PNG, WebP, MP4, and MOV files (validated by magic bytes) for C2PA manifests, IPTC `DigitalSourceType`, XMP, EXIF, PNG generator text chunks, and video container metadata.
- **Highlight** visible Gemini and Veo corner watermarks using read-only bottom-right template matching without modifying original pixels.
- **Explain** each verdict with its supporting evidence, distinguishing cryptographically signed C2PA assertions from unsigned metadata editable by anyone.
- **Clean** allowlisted GPS coordinates, device/camera serial numbers, and owner name/contact details into a new copy while keeping AI provenance intact (and refusing edits on C2PA-signed files with `409 Conflict`).
- **Track** jobs with a live SSE log terminal, searchable/sortable/paginated history, and JSON report exports.

## Verdicts
| Verdict | Meaning |
|---|---|
| `ai_generated` (AI generated) | C2PA or IPTC `trainedAlgorithmicMedia`, PNG generator parameters, or explicit AI generator tags |
| `ai_edited` (AI edited) | `compositeWithTrainedAlgorithmicMedia` or signed AI editing actions |
| `likely_ai_generated` (Likely AI generated) | Only a visible Gemini or Veo corner watermark was matched (unsigned visual indication) |
| `could_not_verify` (Could not verify) | C2PA content credentials are present, but signature or hash validation failed |
| `no_markers_found` (No AI markers found) | Nothing detected. This does **not** prove the file is human-made |

## How it works
```
Upload -> Validate (magic bytes & size) -> SHA-256 -> Read C2PA -> Read EXIF/XMP/IPTC/PNG
       -> Read video container -> Visible watermark check -> Verdict -> Save -> Report
                                                                          |
                                              Optional privacy cleanup -> Verify -> Download
```

## Tech stack
React, TypeScript (strict), Vite, React Router, TanStack Query & Table, Zod, Lucide icons, CSS variables, Python 3.12, FastAPI, Pydantic v2, SQLAlchemy, SQLite, Alembic, `c2pa-python`, ExifTool, FFmpeg/`ffprobe`, OpenCV, Docker, GitHub Actions.

## Quick start (Docker Compose)
Requires Docker with Compose.

```bash
git clone https://github.com/shareefmx/ProvLog.git
cd ProvLog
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

## Limits & Security
- Metadata can be lost, re-encoded, or edited, so results are evidence, not proof.
- ProvLog does not detect or remove invisible watermarks such as SynthID.
- There is no login. Run it locally, or add HTTPS and authentication before exposing it.
- ProvLog never overwrites original uploads and never removes watermarks or AI provenance.
- Magic-byte checks cap images at 25 MB (64 MP decompression-bomb limit) and videos at 500 MB; ExifTool and `ffprobe`/`ffmpeg` run via argument arrays (`shell=False`) with timeouts; stored uploads expire after 24 hours.
- Visible watermark detection uses canonical bottom-right templates evaluated against synthetic marked, unmarked, compressed, and look-alike fixtures; real-world generator styles may vary across software updates.
- `pip-audit` currently notes `CVE-2026-137940` on `pillow 13.0.0` (latest release on PyPI; no upstream fix version available yet).

## Contributing
Create a branch from `main`, add tests, and open a pull request. All CI checks (lint, typecheck, unit/integration, security scans, Playwright E2E, and Docker Compose build) must pass before merging.
