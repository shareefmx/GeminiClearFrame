# ProvenanceDesk Development Progress

## Overall status

- **Current phase:** Phase 6 — Verified privacy cleanup (shipping PR)
- **Overall completion:** 88%
- **Last updated:** 2026-12-29

## Completed

- **Phase 1–5 (merged to `main`):** FastAPI scaffold, SQLite/Alembic schema, `/api/health`, upload validation & safe storage, C2PA/ExifTool/ffprobe/PNG/watermark readers, pure verdict engine, async pipeline, SSE streaming (`LogTerminal`), `InspectPage`, `HistoryPage`, `OverviewPage`, `SettingsPage`, `RepoNotesPage`, and `HelpPage`.
- **Phase 6:**
  - `backend/app/services/cleanup.py`: Explicit allowlist of GPS, serial, and owner tags (`-GPS:all=`, serial, owner/contact flags — never blanket strip); `409 Conflict` when any C2PA manifest is present; copy-then-strip-then-verify re-reading both original and output to assert AI evidence equality and removal of requested tags; automatic deletion of output copy on verification failure; before/after `TagDiff`.
  - `backend/app/api/jobs.py`: `POST /api/jobs/{id}/clean` and `GET /api/jobs/{id}/download`.
  - `frontend/src/components/TagDiff.tsx` and `frontend/src/features/cleanup/CleanupPanel.tsx` integrated into `InspectPage.tsx`, with C2PA disable guard, confirmation modal, before/after diff table, and download link.
  - Tests: `test_cleanup.py` (29/29 backend tests passing) and `CleanupPanel.test.tsx` (9/9 frontend tests passing).

## In progress

- Verifying Phase 6 PR on GitHub Actions (`feat/phase-6-cleanup-verify`).

## Next

- Phase 7 (`feat/ci-cd`): Playwright E2E tests, Dockerfiles & `docker-compose.yml`, full GitHub Actions CI/CD (lint, typecheck, unit/integration/E2E, Docker build + compose smoke test, dependency/security checks, disabled deploy job), and comprehensive `README.md`.

## Testing

| Test | Status | Evidence |
|---|---|---|
| Frontend lint | Passed | `npm run lint` (0 errors) |
| TypeScript | Passed | `npm run typecheck` (0 errors) |
| Backend lint | Passed | `ruff check app tests` (0 errors) |
| Backend tests | Passed | `pytest -v` (29 passed) |
| Frontend tests | Passed | `vitest run` (9 passed) |
| Integration tests | Passed | `test_cleanup.py`, `test_history_reports.py`, `test_pipeline_sse.py`, `test_upload_storage.py` |
| E2E tests | Pending | Phase 7 |
| Docker build | Pending | Phase 7 |
| GitHub Actions | Pending | PR #2–#6 merged; Phase 6 PR opening |

## GitHub

- **Branch:** `feat/phase-6-cleanup-verify`
- **Latest commit:** Pending commit
- **Pull request:** Pending
- **Merge status:** PR #2–#6 merged

## Deployment

- **Status:** NOT DEPLOYED (server details and secrets not provided; deployment jobs remain disabled).

## Known limitations

- Docker / container runtime is not installed on the local macOS host; Docker image builds and Compose smoke tests will be verified in GitHub Actions.
