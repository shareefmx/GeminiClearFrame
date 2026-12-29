# ProvenanceDesk Development Progress

## Overall status

- **Current phase:** Phase 5 — History, reports, and remaining pages (shipping PR)
- **Overall completion:** 75%
- **Last updated:** 2026-12-29

## Completed

- **Phase 1–4 (merged to `main`):** FastAPI scaffold, SQLite/Alembic schema, `/api/health`, upload validation & safe storage, C2PA/ExifTool/ffprobe/PNG/watermark readers, pure verdict engine, async pipeline, SSE streaming (`LogTerminal`), and 3-column `InspectPage`.
- **Phase 5:**
  - `backend/app/api/history.py`: `GET /api/history` with search (filename/SHA-256), verdict filter, date range, sorting, pagination, real SQLite verdict statistics, and recent activity feed.
  - `backend/app/api/jobs.py`: `GET /api/jobs/{id}/report` JSON report export and `DELETE /api/jobs/{id}` removing files and cascading DB records.
  - `frontend/src/components/DataTable.tsx`: TanStack Table wrapper with manual server sorting.
  - `frontend/src/pages/OverviewPage.tsx`, `HistoryPage.tsx`, `SettingsPage.tsx`, `RepoNotesPage.tsx`, `HelpPage.tsx`, and `InspectPage.tsx` JSON report download button.
  - Tests: `test_history_reports.py` (24/24 backend tests passing) and `HistoryPage.test.tsx` (7/7 frontend tests passing).

## In progress

- Verifying Phase 5 PR on GitHub Actions (`feat/phase-5-history-reports`).

## Next

- Phase 6: Verified privacy cleanup (`409` on C2PA, explicit allowlist, re-read verification, before/after tag diff, download).
- Phase 7: Playwright E2E tests, Dockerfiles & `docker-compose.yml`, full CI/CD workflows & security scans, and comprehensive `README.md`.

## Testing

| Test | Status | Evidence |
|---|---|---|
| Frontend lint | Passed | `npm run lint` (0 errors) |
| TypeScript | Passed | `npm run typecheck` (0 errors) |
| Backend lint | Passed | `ruff check app tests` (0 errors) |
| Backend tests | Passed | `pytest -v` (24 passed) |
| Frontend tests | Passed | `vitest run` (7 passed) |
| Integration tests | Passed | `test_history_reports.py`, `test_pipeline_sse.py`, `test_upload_storage.py` |
| E2E tests | Pending | Phase 7 |
| Docker build | Pending | Phase 7 |
| GitHub Actions | Pending | PR #2–#5 merged; Phase 5 PR opening |

## GitHub

- **Branch:** `feat/phase-5-history-reports`
- **Latest commit:** Pending commit
- **Pull request:** Pending
- **Merge status:** PR #2, #3, #4, #5 merged

## Deployment

- **Status:** NOT DEPLOYED (server details and secrets not provided; deployment jobs remain disabled).

## Known limitations

- Docker / container runtime is not installed on the local macOS host; Docker image builds and Compose smoke tests will be verified in GitHub Actions.
