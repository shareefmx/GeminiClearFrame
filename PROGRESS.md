# ProvenanceDesk Development Progress

## Overall status

- **Current phase:** Phase 4 — SSE log and Inspect page (shipping PR)
- **Overall completion:** 60%
- **Last updated:** 2026-12-29

## Completed

- **Phase 1–3 (merged to `main`):** FastAPI scaffold, SQLite/Alembic schema, `/api/health`, upload validation & safe storage, C2PA reader & verification, ExifTool + PNG chunk parser, `ffprobe` video reader, read-only visible Gemini/Veo watermark detector, and pure verdict engine.
- **Phase 4:**
  - `backend/app/services/pipeline.py`: Background inspection pipeline persisting real step events (`upload`, `pipeline`, `c2pa_read`, `c2pa_validation`, `metadata_read`, `video_container`, `watermark_detection`, `verdict`, `completed`).
  - `backend/app/api/jobs.py`: `GET /api/jobs/{id}/events` SSE stream with `since_seq` / `Last-Event-ID` replay, plus full `c2pa`, `metadata`, and `watermark` box payloads on `GET /api/jobs/{id}`.
  - `frontend/src/lib/sse.ts`: Auto-reconnecting EventSource client resuming from last `seq` with Zod validation.
  - `frontend/src/components/LogTerminal.tsx`, `Preview.tsx`, `EvidenceList.tsx`, and `frontend/src/pages/InspectPage.tsx`: 3-column Inspect view with live terminal, watermark highlight bounding box toggle, and signed vs. unsigned evidence badges.
  - Tests: `test_pipeline_sse.py` (23/23 backend tests passing) and `LogTerminal.test.tsx` + `InspectPage.test.tsx` (6/6 frontend tests passing).

## In progress

- Verifying Phase 4 PR on GitHub Actions (`feat/phase-4-sse-inspect`).

## Next

- Phase 5: History search/filter/sort/pagination, JSON report export, DELETE `/api/jobs/{id}`, Overview live stats, Repo Notes, Settings, and Help pages.
- Phase 6: Verified privacy cleanup (`409` on C2PA, explicit allowlist, re-read verification, before/after tag diff, download).
- Phase 7: Playwright E2E tests, Dockerfiles & `docker-compose.yml`, full CI/CD workflows & security scans, and comprehensive `README.md`.

## Testing

| Test | Status | Evidence |
|---|---|---|
| Frontend lint | Passed | `npm run lint` (0 errors) |
| TypeScript | Passed | `npm run typecheck` (0 errors) |
| Backend lint | Passed | `ruff check app tests` (0 errors) |
| Backend tests | Passed | `pytest -v` (23 passed) |
| Frontend tests | Passed | `vitest run` (6 passed) |
| Integration tests | Passed | `test_pipeline_sse.py` + `test_upload_storage.py` |
| E2E tests | Pending | Phase 7 |
| Docker build | Pending | Phase 7 |
| GitHub Actions | Pending | PR #2, #3, #4 merged; Phase 4 PR opening |

## GitHub

- **Branch:** `feat/phase-4-sse-inspect`
- **Latest commit:** Pending commit
- **Pull request:** Pending
- **Merge status:** PR #2, #3, #4 merged

## Deployment

- **Status:** NOT DEPLOYED (server details and secrets not provided; deployment jobs remain disabled).

## Known limitations

- Docker / container runtime is not installed on the local macOS host; Docker image builds and Compose smoke tests will be verified in GitHub Actions.
