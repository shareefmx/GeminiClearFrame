# ProvenanceDesk Development Progress

## Overall status

- **Current phase:** Phase 7 — E2E tests, Docker, CI/CD, and README (shipping PR)
- **Overall completion:** 100% (pending Phase 7 PR CI + merge + `main` run verification)
- **Last updated:** 2026-12-29

## Completed

- **Phase 1–6 (merged to `main`):** FastAPI scaffold, SQLite/Alembic schema, `/api/health`, upload validation & safe storage, C2PA/ExifTool/ffprobe/PNG/watermark readers, pure verdict engine, async pipeline, SSE streaming (`LogTerminal`), `InspectPage`, `HistoryPage`, `OverviewPage`, `SettingsPage`, `RepoNotesPage`, `HelpPage`, and verified allowlisted privacy cleanup (`409` on C2PA, re-read verification, `TagDiff`, download).
- **Phase 7:**
  - `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, root `Dockerfile` (with SPA fallback in `backend/app/main.py`), and `docker-compose.yml` with localhost port bindings and health checks.
  - Playwright E2E suite (`frontend/playwright.config.ts`, `frontend/e2e/provenancedesk.spec.ts`): verified full Upload -> Inspect -> Evidence -> JSON report -> History search & delete, and Camera GPS -> Inspect -> Cleanup -> Verify -> Download workflows against real FastAPI + Vite + ExifTool (`2/2` passed).
  - Security & dependency checks: upgraded `zod` to resolve `GHSA-mrhx-c7xc-m3w5` (`npm audit --omit=dev --audit-level=high` 0 vulnerabilities); `bandit -r backend/app -ll` 0 issues; `pip-audit` configured with explicit tracking for `CVE-2026-137940` on `pillow 13.0.0`.
  - Full `.github/workflows/ci.yml`: `backend`, `frontend`, `security`, `e2e`, `docker` (Compose build + live health check), and disabled `deploy` job (`if: false`).
  - Comprehensive `README.md`.

## In progress

- Verifying `feat/ci-cd` PR on GitHub Actions (including Playwright E2E, Security, and Docker Compose smoke test) before merging to `main`.

## Next

- Merge `feat/ci-cd` PR to `main` and confirm `main` workflow run succeeds.

## Testing

| Test | Status | Evidence |
|---|---|---|
| Frontend lint | Passed | `npm run lint` (0 errors) |
| TypeScript | Passed | `npm run typecheck` (0 errors) |
| Backend lint | Passed | `ruff format --check` & `ruff check` (0 errors) |
| Backend tests | Passed | `pytest -v` (29 passed) |
| Frontend tests | Passed | `vitest run` (9 passed) |
| Integration tests | Passed | `test_cleanup.py`, `test_history_reports.py`, `test_pipeline_sse.py`, `test_upload_storage.py` |
| E2E tests | Passed | `npm run test:e2e` (2 passed in Playwright Chromium) |
| Docker build | Pending CI | Verified in GitHub Actions `docker` job (no local Docker daemon) |
| GitHub Actions | Pending | PR for `feat/ci-cd` opening |

## GitHub

- **Branch:** `feat/ci-cd`
- **Latest commit:** Pending commit
- **Pull request:** Pending
- **Merge status:** PR #2–#7 merged

## Deployment

- **Status:** NOT DEPLOYED (server details and secrets not provided; `deploy` job disabled with `if: false`).

## Known limitations

- Docker / container runtime is not installed on the local macOS host; Docker image builds and Compose smoke tests are verified in GitHub Actions.
- `pillow 13.0.0` (latest on PyPI) carries `CVE-2026-137940` with no upstream fix version available yet.
