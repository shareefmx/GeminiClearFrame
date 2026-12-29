# Migration Plan — ProvLog to MediaLens

## Goal
Transform the existing verified ProvLog codebase into **MediaLens** (`"Understand Your Media. Protect Your Privacy. Preserve Its Provenance."`) incrementally inside the existing repository, preserving working database data, tests, Docker setup, and provenance-preservation guarantees.

## Migration Phases

1. **Phase 1 — Audit & Reference Repo Analysis:** Run baseline tests, clone/inspect `GeminiWatermarkTool` & `VeoWatermarkRemover`, publish `PROJECT_AUDIT.md`, `REPOSITORY_ANALYSIS.md`, and `PROGRESS.md`.
2. **Phase 2 — Branding & Migration Plan:** Publish `MIGRATION_PLAN.md`, update product identity (`MediaLens`, tagline, description, config, titles, storage keys with fallback reads).
3. **Phase 3 — Dashboard & Navigation Shell:** 3-section sidebar (`MAIN`, `TOOLS`, `SYSTEM` — 11 items), Overview with live SQLite breakdown stats, `recharts` file-type & daily-activity charts, and full System Status panel.
4. **Phase 4 — Image Analyzer & Image Adapter:** `backend/app/adapters/image_adapter.py` (3-stage Spatial NCC + Gradient NCC + Variance Analysis across V1/V2 corner profiles, TIFF/BMP support, ICC/bit-depth/aspect-ratio properties) + `ImageAnalyzerPage.tsx` (multi-upload, zoom/pan/fullscreen, detection overlay).
5. **Phase 5 — Video Analyzer & Video Adapter:** `backend/app/adapters/video_adapter.py` (12-frame multi-frame probe, MKV/WEBM/AVI support, FFprobe stream details, frame extraction endpoints `GET /api/jobs/{id}/frames`) + `VideoAnalyzerPage.tsx` (player, frame timeline, frame-level watermark detections).
6. **Phase 6 — Metadata Inspector:** `MetadataInspectorPage.tsx` (organized EXIF/IPTC/XMP/ICC/GPS/Video/C2PA sections, searchable metadata table, raw JSON view, CSV + JSON report export).
7. **Phase 7 — AI Detection Engine:** `AIDetectionPage.tsx` mapping evidence clearly into MediaLens detection categories with SynthID verification status and honest no-proof notices.
8. **Phase 8 — Privacy Cleanup:** Dedicated `PrivacyCleanupPage.tsx`, selective personal comment/GPS/serial/owner removal with pre-cleanup field preview and verified before/after diff.
9. **Phase 9 — Batch Processing & Processing History:** Additive Alembic migration `0002_medialens_batches.py` (`batches` table, `jobs.batch_id`, `jobs.duration_ms`, `jobs.operation`), `POST /api/batches` + cancel/pause/resume/retry, `BatchProcessingPage.tsx`, and upgraded `HistoryPage.tsx` (record delete option that preserves media files unless requested).
10. **Phase 10 — Live Logs:** Global `GET /api/logs` + `GET /api/logs/stream` SSE endpoint and `LiveLogsPage.tsx` (severity/search/date/job filters, copy/download, sanitized payloads).
11. **Phase 11–12 — Full Verification, CI/CD & Documentation:** Expand Pytest, Vitest, and Playwright E2E coverage; run Ruff, Mypy, ESLint, `tsc`, Bandit, `pip-audit`, `npm audit`, and Docker Compose CI; deliver `INSTALLATION.md`, `ARCHITECTURE.md`, `PRIVACY.md`, `SECURITY.md`, `API_DOCUMENTATION.md`, and updated `README.md`.
