# MediaLens Architecture

> *Understand Your Media. Protect Your Privacy. Preserve Its Provenance.*

MediaLens preserves the existing ProvLog repository structure and FastAPI + React + SQLite core while organising processing engines, adapters, persistence, and UI routes cleanly.

---

## High-Level System Diagram

```
+-------------------------------------------------------------------+
|                     React 19 + TypeScript SPA                     |
|  Overview · Image Analyzer · Video Analyzer · AI Detection        |
|  Metadata Inspector · Privacy Cleanup · Batch Processing          |
|  History · Live Logs (SSE) · Repo Notes · Settings · Help         |
+---------------------------------+---------------------------------+
                                  | HTTP + SSE (/api/*)
+---------------------------------v---------------------------------+
|                        FastAPI Application                        |
|  /api/inspect  /api/batches  /api/jobs/*  /api/history            |
|  /api/dashboard/stats  /api/logs  /api/logs/stream  /api/health   |
+-------+------------+--------------+---------------+---------------+
        |            |              |               |
        v            v              v               v
+--------------+ +---------+ +--------------+ +-------------------+
| Validation   | | Image   | | Video        | | Metadata & C2PA   |
| Magic Bytes  | | Adapter | | Adapter      | | ExifTool + PNG    |
| SHA-256      | | GWT NCC | | FFprobe/OpenCV| | c2pa-python       |
+--------------+ +----+----+ +------+-------+ +---------+---------+
                      |             |                   |
                      +------+------+-------------------+
                             v
               +---------------------------+
               | Pure Verdict Engine       |
               | & Cleanup Verifier        |
               +-------------+-------------+
                             |
                             v
               +---------------------------+
               | SQLite (SQLAlchemy)       |
               | batches, jobs, evidence,  |
               | events, outputs           |
               +---------------------------+
```

---

## Directory Layout

```
ProvLog/
├── backend/
│   ├── alembic/versions/
│   │   ├── 0001_initial.py               # Base schema: jobs, evidence, events, outputs
│   │   └── 0002_medialens_schema.py      # Additive batches table & jobs metadata/frames columns
│   ├── app/
│   │   ├── adapters/
│   │   │   ├── image_adapter.py          # Read-only 3-stage NCC detector + Pillow technical props
│   │   │   └── video_adapter.py          # Read-only 12-frame FFmpeg/OpenCV probe + FFprobe streams
│   │   ├── api/
│   │   │   ├── batches.py                # Multi-file batch jobs (create/list/get/pause/resume/cancel/retry)
│   │   │   ├── health.py                 # C2PA, ExifTool, FFmpeg, FFprobe, GPU & disk health
│   │   │   ├── history.py                # Searchable history & /api/dashboard/stats aggregates
│   │   │   ├── inspect.py                # Single-file upload + background inspection trigger
│   │   │   ├── jobs.py                   # Job details, SSE events, media/frames, JSON/CSV report, cleanup
│   │   │   └── logs.py                   # Global log filtering & SSE log stream
│   │   ├── core/                         # Settings, structured AppError, JSON logging
│   │   ├── models/                       # SQLAlchemy ORM models (db.py) & Pydantic v2 schemas (schemas.py)
│   │   ├── services/                     # validate, storage, c2pa_reader, exif_reader, video_reader,
│   │   │                                 # watermark_detector, verdict, cleanup, events, pipeline
│   │   └── main.py
│   └── tests/                            # Pytest unit, adapter, cleanup, security, and API tests
├── frontend/
│   ├── src/
│   │   ├── app/                          # AppLayout, router, TanStack QueryClientProvider
│   │   ├── components/                   # Sidebar, Topbar, Card, StatCard, Dropzone, Preview, VerdictBadge,
│   │   │                                 # EvidenceList, TagDiff, LogTerminal, Modal, DataTable, Button
│   │   ├── features/                     # inspect/, history/, cleanup/ hooks & components
│   │   ├── lib/                          # Typed Axios-free fetch API client, Zod schemas, SSE subscribers, theme
│   │   ├── pages/                        # 12 routed MediaLens pages
│   │   └── styles/                       # Design tokens (light/dark CSS variables) & layout rules
│   └── e2e/                              # Playwright end-to-end tests
├── docker-compose.yml                    # Isolated backend (8000) + Nginx frontend (8080)
└── Dockerfile                            # Combined single-container image
```

---

## Processing Pipeline (`services/pipeline.py`)

When a file is uploaded via `POST /api/inspect` or `POST /api/batches`:

1. **Validate & Store (`services/storage.py`, `services/validate.py`):** Streams chunks with size enforcement (25 MB image / 500 MB video), validates MIME via magic-byte inspection (`JPEG`, `PNG`, `WebP`, `TIFF`, `BMP`, `HEIC`, `MP4`, `MOV`, `MKV`, `WEBM`, `AVI`), computes SHA-256, and saves under a UUID storage key.
2. **Pause / Cancel Check:** Before background execution starts, batch jobs honour `paused` or `cancelled` states persisted in SQLite.
3. **C2PA Inspection (`services/c2pa_reader.py`):** Runs `c2pa-python` `Reader` to detect manifest presence, cryptographic signature validity, issuer/generator labels, and assertions (`c2pa.ai_generative_training`, `trainedAlgorithmicMedia`, `compositeWithTrainedAlgorithmicMedia`). Invalid/tampered manifests retain safely extracted claims for UI transparency.
4. **EXIF / XMP / IPTC / PNG Text (`services/exif_reader.py`):** Executes ExifTool via argument array (`shell=False`) and reads PNG `tEXt`/`iTXt`/`zTXt` generator parameters (A1111, ComfyUI, NovelAI, Draw Things).
5. **Technical & Container Inspection (`adapters/image_adapter.py`, `adapters/video_adapter.py`, `services/video_reader.py`):** Extracts dimensions, aspect ratio, colour mode, ICC/bit-depth (Pillow with `MAX_IMAGE_PIXELS` bomb guard), and FFprobe stream/container metadata.
6. **Read-Only Visible Watermark Probe (`adapters/image_adapter.py`, `adapters/video_adapter.py`):**
   - **Images:** Checks bottom-right crops against Gemini V2 (96x96 alpha matte), Gemini V1 (48x48), and Veo corner patterns using 3-stage Spatial NCC + Sobel Gradient NCC + Variance Analysis.
   - **Videos:** Samples up to 12 evenly spaced keyframes with FFmpeg, persists PNG frames in `data/frames/{job_id}/` for UI timeline scrubbing, and scores each frame read-only.
7. **Verdict Engine (`services/verdict.py`):** Pure function mapping evidence + C2PA validation status in strict priority order:
   1. `could_not_verify`
   2. `ai_generated`
   3. `ai_edited`
   4. `likely_ai_generated`
   5. `no_markers_found` (always paired with the disclaimer that missing markers do not prove human creation)
8. **Persistence & Events (`services/events.py`):** Each stage inserts monotonically sequenced rows into `events` streamed over `GET /api/jobs/{id}/events` and `GET /api/logs/stream`.

---

## Privacy Cleanup Engine (`services/cleanup.py`)

1. Rejects any file carrying a C2PA manifest (`HTTP 409 C2PA_PROTECTED`) because modifying metadata invalidates cryptographic signatures.
2. Reads existing metadata to build an eligible personal-tag preview (`GET /api/jobs/{id}/privacy-preview`).
3. Copies the original file (never modifies the original) and strips **only** allowlisted tags for selected categories:
   - `gps`: GPS coordinates, timestamps, altitude, processing method
   - `serial`: Camera/lens serial numbers and body IDs
   - `owner`: `Artist`, `Creator`, `OwnerName`, `Contact`, `XPAuthor`, etc.
   - `comments`: Private `UserComment` / `Comment` fields **excluding** any comment matching AI generator keywords (`steps:`, `sampler:`, `cfg scale`, `comfyui`, `stable diffusion`, `midjourney`, `dall-e`, etc.)
4. Re-reads both original and output files, verifies targeted personal tags are absent, and asserts **all AI provenance evidence lists match identically**; any discrepancy deletes the output copy and fails verification.
