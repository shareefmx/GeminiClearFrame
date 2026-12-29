# ProvenanceDesk Development Progress

## Overall status

- **Current phase:** Phase 3 — Readers, watermark detector, verdict engine (shipping PR)
- **Overall completion:** 45%
- **Last updated:** 2026-12-29

## Completed

- **Phase 1 (merged to `main`):** FastAPI scaffold, SQLite/Alembic schema, `GET /api/health`, React + TypeScript + Vite + TanStack Query + Zod + CSS variables light/dark shell, baseline CI.
- **Phase 2 (merged to `main`):** Magic-byte validation, size limits, decompression-bomb protection, randomized storage + SHA-256 + 24h retention purge, `POST /api/inspect`, `GET /api/jobs/{id}`, `GET /api/jobs/{id}/media`, frontend `Dropzone`.
- **Phase 3:**
  - `c2pa_reader.py`: `c2pa-python` manifest extraction, signature & hash verification, trust status, and tampered-claim extraction.
  - `exif_reader.py`: ExifTool metadata extraction + direct PNG `tEXt`/`zTXt`/`iTXt` generator parameter parsing.
  - `video_reader.py`: `ffprobe` container & stream metadata inspection.
  - `watermark_detector.py`: Read-only bottom-right template matching for visible Gemini 4-point star & Veo wordmark on images and sampled video frames (`ffmpeg`), with concavity anti-false-positive verification.
  - `verdict.py`: Pure priority-ordered verdict engine (`could_not_verify` -> `ai_generated` -> `ai_edited` -> `likely_ai_generated` -> `no_markers_found` with required disclaimer).
  - Real C2PA, ExifTool, FFmpeg, and OpenCV tests (`test_readers_verdict.py`, `test_watermark.py`, 21/21 backend tests passing).

## In progress

- Verifying Phase 3 PR on GitHub Actions (`feat/phase-3-readers-verdict`).

## Next

- Phase 4: Real-time SSE event log, background inspection pipeline runner, and 3-column Inspect page with watermark highlight overlay.
- Phase 5: History search/filter/sort/pagination, JSON report export, Overview live stats, Repo Notes, Settings, and Help pages.
- Phase 6: Verified privacy cleanup (`409` on C2PA, explicit allowlist, re-read verification, before/after tag diff, download).
- Phase 7: Playwright E2E tests, Dockerfiles & `docker-compose.yml`, full CI/CD workflows & security scans, and comprehensive `README.md`.

## Testing

| Test | Status | Evidence |
|---|---|---|
| Frontend lint | Passed | `npm run lint` (0 errors) |
| TypeScript | Passed | `npm run typecheck` (0 errors) |
| Backend lint | Passed | `ruff check app tests` (0 errors) |
| Backend tests | Passed | `pytest -v` (21 passed) |
| Frontend tests | Passed | `vitest run` (2 passed) |
| Integration tests | Passed | `test_upload_storage.py`, `test_readers_verdict.py`, `test_watermark.py` |
| E2E tests | Pending | Phase 7 |
| Docker build | Pending | Phase 7 |
| GitHub Actions | Pending | PR #2, #3 merged; Phase 3 PR opening |

## GitHub

- **Branch:** `feat/phase-3-readers-verdict`
- **Latest commit:** Pending commit
- **Pull request:** Pending
- **Merge status:** Phase 1 (#2) and Phase 2 (#3) merged

## Deployment

- **Status:** NOT DEPLOYED (server details and secrets not provided; deployment jobs remain disabled).

## Known limitations

- Docker / container runtime is not installed on the local macOS host; Docker image builds and Compose smoke tests will be verified in GitHub Actions.
