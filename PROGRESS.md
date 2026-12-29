# ProvenanceDesk Development Progress

## Overall status

- **Current phase:** Phase 7 — E2E tests, Docker, CI/CD, and README (complete)
- **Overall completion:** 100%
- **Last updated:** 2026-12-29

## Completed

- **Phase 1 (PR #2):** FastAPI scaffold, SQLite ORM & Alembic migration `0001_initial`, `GET /api/health`, React + strict TypeScript + Vite + TanStack Query + Zod + CSS variables light/dark shell, baseline CI.
- **Phase 2 (PR #3):** Magic-byte validation (`validate.py`), size limits (25 MB image / 500 MB video), decompression-bomb protection, randomized storage + SHA-256 + 24h retention purge (`storage.py`), `POST /api/inspect`, `GET /api/jobs/{id}`, `GET /api/jobs/{id}/media`, frontend `Dropzone`.
- **Phase 3 (PR #4):** Real `c2pa-python` manifest/signature verification (`c2pa_reader.py`), ExifTool + PNG chunk parser (`exif_reader.py`), `ffprobe` video container reader (`video_reader.py`), read-only visible Gemini/Veo corner watermark template matching (`watermark_detector.py`), and pure priority verdict engine (`verdict.py`).
- **Phase 4 (PR #5):** Background inspection pipeline (`pipeline.py`), `GET /api/jobs/{id}/events` SSE stream with `since_seq` / `Last-Event-ID` replay, auto-reconnecting SSE client (`sse.ts`), `LogTerminal`, `Preview` with watermark highlight toggle, `EvidenceList`, and 3-column `InspectPage`.
- **Phase 5 (PR #6):** `GET /api/history` search/filter/sort/pagination + real SQLite verdict statistics, `GET /api/jobs/{id}/report` JSON export, `DELETE /api/jobs/{id}`, TanStack `DataTable`, `HistoryPage` with delete confirmation modal, `OverviewPage`, `SettingsPage`, `RepoNotesPage`, and `HelpPage`.
- **Phase 6 (PR #7):** Verified allowlisted privacy cleanup (`cleanup.py`, `409` on C2PA, explicit GPS/serial/owner allowlist, re-read verification, auto-delete on mismatch), `POST /api/jobs/{id}/clean`, `GET /api/jobs/{id}/download`, `TagDiff`, and `CleanupPanel`.
- **Phase 7 (PR #8 on `feat/ci-cd`):** `Dockerfile`, `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, `docker-compose.yml`, Playwright E2E suite (`2/2` passed locally and in CI), Bandit + `pip-audit` + `npm audit` security checks, Docker & Compose build/health smoke test in GitHub Actions, disabled `deploy` job (`if: false`), and `README.md`.

## In progress

- Merging PR #8 (`feat/ci-cd`) to `main` and confirming `main` branch CI run.

## Next

- Deployment remains disabled (`NOT DEPLOYED`) until server details and secrets are provided by the user.

## Testing

| Test | Status | Evidence |
|---|---|---|
| Frontend lint | Passed | `npm run lint` (0 errors) |
| TypeScript | Passed | `npm run typecheck` (0 errors) |
| Backend lint | Passed | `ruff format --check` & `ruff check` (0 errors) |
| Backend tests | Passed | `pytest -v` (29 passed) |
| Frontend tests | Passed | `vitest run` (9 passed) |
| Integration tests | Passed | `test_cleanup.py`, `test_history_reports.py`, `test_pipeline_sse.py`, `test_upload_storage.py` |
| E2E tests | Passed | `npm run test:e2e` (2 passed in Playwright Chromium; passed in CI) |
| Security checks | Passed | `bandit` (0 medium/high), `npm audit --omit=dev --audit-level=high` (0), `pip-audit` (0 unignored) |
| Docker build | Passed | `docker build` + `docker compose up -d --build` + `/api/health` verified in CI |
| GitHub Actions | Passed | All 5 active jobs passed on PR #8 (`feat/ci-cd`) |

## GitHub

- **Branch:** `feat/ci-cd` -> merging to `main`
- **Pull request:** PR #8 (`https://github.com/shareefmx/ProvLog/pull/8`)
- **Merge status:** PR #2–#7 merged; PR #8 ready to merge

## Deployment

- **Status:** NOT DEPLOYED (server details and secrets not provided; `deploy` job disabled with `if: false`).

## Known limitations

- Docker / container runtime is not installed on the local macOS host; Docker image builds and Compose smoke tests are verified via GitHub Actions.
- `pillow 13.0.0` (latest release on PyPI) carries `CVE-2026-137940` with no upstream fix version available yet.
