# ProvLog Development Progress

## Overall status

- **Current phase:** Version 1.0 complete + ProvLog branding alignment
- **Overall completion:** 100%
- **Last updated:** 2026-12-29

## Phase & Acceptance Checklist

| Phase | Acceptance Test | Status | Evidence |
|---|---|---|---|
| 1. Scaffold, health check, app shell | `test_health.py`, `test_db.py`, `AppShell.test.tsx` | Done | Merged to `main` via PR #2 (`186cf23`) |
| 2. Upload, validation, storage | `test_upload_storage.py`, `Dropzone.test.tsx` | Done | Merged to `main` via PR #3 (`a7ecc70`) |
| 3. Readers, watermark detector, verdict | `test_readers_verdict.py`, `test_watermark.py` | Done | Merged to `main` via PR #4 (`ab2a8e9`) |
| 4. SSE log & Inspect page | `test_pipeline_sse.py`, `LogTerminal.test.tsx`, `InspectPage.test.tsx` | Done | Merged to `main` via PR #5 (`abd2fcd`) |
| 5. History, reports, Overview, Settings, Repo Notes, Help | `test_history_reports.py`, `HistoryPage.test.tsx` | Done | Merged to `main` via PR #6 (`6e3a3d5`) |
| 6. Verified privacy cleanup | `test_cleanup.py`, `CleanupPanel.test.tsx` | Done | Merged to `main` via PR #7 (`c364dbe`) |
| 7. E2E, Docker, CI/CD, README | `provenancedesk.spec.ts`, Docker Compose CI smoke test | Done | Merged to `main` via PR #8 (`4da7032`), `main` run `52486763985` passed |
| 8. ProvLog branding & merged README alignment | Full backend/frontend/security/E2E/CI verification | In progress | `feat/rebrand-provlog` |

## Testing

| Test | Status | Evidence |
|---|---|---|
| Frontend lint | Passed | `npm run lint` (0 errors) |
| TypeScript | Passed | `npm run typecheck` (0 errors) |
| Backend lint | Passed | `ruff format --check` & `ruff check` (0 errors) |
| Backend tests | Passed | `pytest -v` (29 passed) |
| Frontend tests | Passed | `vitest run` (9 passed) |
| E2E tests | Passed | `npm run test:e2e` (2 passed in Playwright Chromium) |
| Security checks | Passed | `bandit` (0 medium/high), `pip-audit` (0 unignored), `npm audit --omit=dev --audit-level=high` (0) |
| Docker build | Pending CI on `feat/rebrand-provlog` | GitHub Actions `docker` job |

## GitHub

- **Branch:** `feat/rebrand-provlog`
- **Previous `main` commit:** `4da7032` (CI run `52486763985` passed)
- **Pull request:** Pending

## Deployment

- **Status:** NOT DEPLOYED (server details, HTTPS/authentication setup, and secrets not provided; `deploy` job disabled with `if: false`).

## Known limitations

- Docker / container runtime is not installed on the local macOS host; Docker image builds and Compose smoke tests are verified via GitHub Actions.
- `pillow 13.0.0` (latest release on PyPI) carries `CVE-2026-137940` with no upstream fix version available yet.
