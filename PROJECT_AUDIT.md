# Project Audit — ProvLog to MediaLens

**Date:** 2026-12-29  
**Baseline commit:** `b38bac6` (`main`)

## 1. Existing Architecture Summary

### Backend (`backend/`)
- **Framework:** FastAPI (`app/main.py`) with Pydantic v2 (`app/models/schemas.py`), Pydantic Settings (`app/core/config.py`), structured error handlers (`app/core/errors.py`), SQLAlchemy 2.0 + SQLite + Alembic (`app/models/db.py`, `alembic/versions/0001_initial.py`).
- **Database tables:** `jobs`, `evidence`, `events`, `outputs` (all with FK cascade deletes and indexes).
- **API routes (`/api`):**
  - `GET /api/health` (`app/api/health.py`): real checks for `c2pa-python`, `exiftool`, `ffprobe`, and local storage.
  - `POST /api/inspect` (`app/api/inspect.py`): multipart upload, magic-byte validation, SHA-256, background pipeline.
  - `GET /api/jobs/{id}`, `GET /api/jobs/{id}/events` (SSE with `since_seq` / `Last-Event-ID`), `GET /api/jobs/{id}/media`, `GET /api/jobs/{id}/report`, `POST /api/jobs/{id}/clean`, `GET /api/jobs/{id}/download`, `DELETE /api/jobs/{id}` (`app/api/jobs.py`).
  - `GET /api/history` (`app/api/history.py`): search, verdict/date filtering, sorting, pagination, verdict stats, and recent activity.
- **Services (`app/services/`):**
  - `validate.py`: magic-byte detection (`JPG`, `PNG`, `WebP`, `MP4`, `MOV`), size caps (25 MB image / 500 MB video), 64 MP decompression-bomb protection.
  - `storage.py`: chunked streaming SHA-256, randomized storage keys, path containment, 24h retention purge.
  - `c2pa_reader.py`: `c2pa-python` manifest/signature/hash validation + claim extraction on tampered manifests.
  - `exif_reader.py`: ExifTool extraction (`shell=False`) + PNG `tEXt`/`zTXt`/`iTXt` generator chunk decoder.
  - `video_reader.py`: `ffprobe` format & stream metadata extraction (`shell=False`).
  - `watermark_detector.py`: read-only OpenCV bottom-right template matching for Gemini star & Veo wordmark across images and `ffmpeg`-sampled video frames.
  - `verdict.py`: pure priority verdict engine (`could_not_verify` -> `ai_generated` -> `ai_edited` -> `likely_ai_generated` -> `no_markers_found`).
  - `cleanup.py`: `409` guard on C2PA manifests, explicit GPS/serial/owner allowlist, post-cleanup re-read verification, automatic deletion on mismatch, tag diff.
  - `pipeline.py`, `events.py`: background execution + persistent SSE events.

### Frontend (`frontend/`)
- **Stack:** React 19, TypeScript (strict), Vite 6, React Router 7, TanStack Query 5, TanStack Table 8, Zod 4, Lucide icons, CSS variables (light & dark themes).
- **Existing pages:** `OverviewPage`, `InspectPage`, `HistoryPage`, `RepoNotesPage`, `SettingsPage`, `HelpPage`.
- **Existing components:** `Sidebar`, `Topbar`, `Card`, `StatCard`, `Button`, `DataTable`, `Dropzone`, `Preview`, `VerdictBadge`, `EvidenceList`, `TagDiff`, `LogTerminal`, `Modal`, `CleanupPanel`.

### Baseline Verification Results (before migration)
- Backend `pytest`: **29/29 passed**
- Frontend `vitest`: **9/9 passed** (6 test files)
- E2E `playwright`: **2/2 passed**
- GitHub Actions `main` run `52490656117`: **all 5 active jobs succeeded** (`Backend`, `Frontend`, `Security`, `Playwright E2E`, `Docker & Compose`).

## 2. Reusable vs. Gaps for MediaLens

| Area | Reusable As-Is | Gaps / Required Transformation |
|---|---|---|
| Identity & Branding | Core codebase, tests, Docker, CI | Rebrand `ProvLog` -> `MediaLens` (`"Understand Your Media. Protect Your Privacy. Preserve Its Provenance."`) |
| Sidebar & Overview | Layout, light/dark CSS tokens, `StatCard` | Expand sidebar to 3 groups (MAIN / TOOLS / SYSTEM, 11 items); add `recharts` file-type & daily-activity charts, real counts for images/videos/watermarks/C2PA/cleanups, and full system status |
| Image Analyzer | `validate.py`, `exif_reader.py`, `watermark_detector.py`, `Preview.tsx` | Dedicated `image_adapter.py` implementing 3-stage NCC (Spatial + Gradient + Variance) inspired by `GeminiWatermarkTool`, TIFF/BMP image support, technical properties (dimensions, aspect ratio, color space, bit depth, ICC), zoom/pan/fullscreen preview |
| Video Analyzer | `video_reader.py`, `ffmpeg` sampling, `<video>` | Dedicated `video_adapter.py` with 12-frame multi-frame probe inspired by `VeoWatermarkRemover`, MKV/WEBM/AVI container support, frame extraction API + interactive timeline & frame-level detection overlays |
| AI Detection & Metadata | `c2pa_reader.py`, `exif_reader.py`, `verdict.py`, `EvidenceList.tsx` | Dedicated `AIDetectionPage` and `MetadataInspectorPage` (organized EXIF/IPTC/XMP/ICC/GPS/Stream tabs, searchable tags, raw JSON tree, CSV + JSON export, SynthID verification availability note) |
| Privacy Cleanup | `cleanup.py`, `CleanupPanel.tsx`, `TagDiff.tsx` | Dedicated `PrivacyCleanupPage` with pre-clean field inspection, explanations, selective removal (including private comments), and preserved-provenance report |
| Batch Processing | `pipeline.py`, `jobs` table | New `batches` table + Alembic migration `0002`, `POST /api/batches` multi-upload, pause/resume/cancel/retry, `BatchProcessingPage` |
| History & Live Logs | `history.py`, `HistoryPage.tsx`, `LogTerminal.tsx` | Dedicated `LiveLogsPage` (`GET /api/logs`, global SSE stream, severity/date/search filters, sanitized logs); explicit history record deletion preserving original file option |

## 3. Non-Negotiable Constraints Retained
- MediaLens will **never** implement watermark removal or AI-evidence stripping intended to conceal AI provenance, C2PA, SynthID, or attribution marks (Rules 1.8, 1.9, 1.11).
- All watermark inspection remains strictly **read-only**; original uploads are never overwritten.
