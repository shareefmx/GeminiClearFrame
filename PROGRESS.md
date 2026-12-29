# ProvenanceDesk Development Progress

## Overall status

- **Current phase:** Phase 2 — Upload, validation, storage (shipping PR)
- **Overall completion:** 30%
- **Last updated:** 2026-12-29

## Completed

- **Phase 1 (merged to `main`):** FastAPI scaffold, SQLite ORM & Alembic migration `0001_initial`, `GET /api/health` verifying `c2pa-python`, `exiftool`, `ffprobe`, and storage; React + strict TypeScript + Vite + TanStack Query + Zod + CSS variables light/dark shell; baseline `.github/workflows/ci.yml`.
- **Phase 2:** Magic-byte validation (`validate.py`) for JPG/PNG/WebP/MP4/MOV + decompression-bomb check; streaming SHA-256 + randomized storage + path traversal containment + 24h retention purge (`storage.py`); `POST /api/inspect`, `GET /api/jobs/{id}`, `GET /api/jobs/{id}/media`; frontend Zod schemas, upload API client, and `Dropzone` component.

## In progress

- Verifying Phase 2 PR on GitHub Actions (`feat/phase-2-upload-storage`).

## Next

- Phase 3: C2PA reader & signature verification, ExifTool reader, ffprobe video reader, PNG generator parameter detector, visible Gemini/Veo watermark detector, and pure verdict engine with unit tests.
- Phase 4: Real-time SSE event log, job runner, and 3-column Inspect page with watermark highlight overlay.
- Phase 5: History search/filter/sort/pagination, JSON report export, Overview live stats, Repo Notes, Settings, and Help pages.
- Phase 6: Verified privacy cleanup (`409` on C2PA, explicit allowlist, re-read verification, before/after tag diff, download).
- Phase 7: Playwright E2E tests, Dockerfiles & `docker-compose.yml`, full CI/CD workflows & security scans, and comprehensive `README.md`.

## Testing

| Test | Status | Evidence |
|---|---|---|
| Frontend lint | Passed | `npm run lint` (0 errors) |
| TypeScript | Passed | `npm run typecheck` (0 errors) |
| Backend lint | Passed | `ruff check app tests` (0 errors) |
| Backend tests | Passed | `pytest -v` (10 passed) |
| Frontend tests | Passed | `vitest run` (2 passed) |
| Integration tests | Passed | `test_upload_storage.py` (6 passed) |
| E2E tests | Pending | Phase 7 |
| Docker build | Pending | Phase 7 |
| GitHub Actions | Pending | PR #2 merged; Phase 2 PR opening |

## GitHub

- **Branch:** `feat/phase-2-upload-storage`
- **Latest commit:** Pending commit
- **Pull request:** Pending
- **Merge status:** Phase 1 PR #2 merged (`main` updated)

## Deployment

- **Status:** NOT DEPLOYED (server details and secrets not provided; deployment jobs remain disabled).

## Known limitations

- Docker / container runtime is not installed on the local macOS host; Docker image builds and Compose smoke tests will be verified in GitHub Actions.
