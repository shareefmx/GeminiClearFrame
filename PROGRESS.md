# ProvenanceDesk Development Progress

## Overall status

- **Current phase:** Phase 1 — Scaffold, health check, app shell (verifying CI)
- **Overall completion:** 15%
- **Last updated:** 2026-12-29

## Completed

- Initial repository inspection (`main` contains `README.md`, `LICENSE`, `.gitignore`; draft PR #1 left untouched).
- Local tooling verified: Python 3.12.14, Node v22.23.5, npm 10.9.9, ffprobe 9.1, ExifTool 13.68, GitHub CLI (`shareefmx`).
- Phase 1 backend scaffold: FastAPI app (`backend/app/main.py`), settings/logging/structured errors (`backend/app/core/`), SQLite ORM & Alembic migration (`backend/app/models/db.py`, `backend/alembic/`), `/api/health` endpoint verifying `c2pa-python`, `exiftool`, `ffprobe`, and storage readiness.
- Phase 1 backend tests: `tests/test_health.py` and `tests/test_db.py` (4/4 passed) + `ruff check` passed.
- Phase 1 frontend scaffold: React + strict TypeScript + Vite + React Router + TanStack Query + Zod + CSS variables light/dark design system (`Sidebar`, `Topbar`, `Card`, `StatCard`, `Button`, `VerdictBadge`, `Modal`, and 6 pages).
- Phase 1 frontend verification: ESLint, `tsc --noEmit`, Vitest (`AppShell.test.tsx` 1/1 passed), and Vite production build succeeded.
- Baseline GitHub Actions CI workflow added (`.github/workflows/ci.yml`).

## In progress

- Shipping Phase 1 PR (`feat/phase-1-scaffold`) and verifying GitHub Actions checks.

## Next

- Phase 2: Upload endpoint, magic-byte validation, size limits, SHA-256 hashing, randomized local storage, and 24-hour retention cleanup.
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
| Backend tests | Passed | `pytest -v` (4 passed) |
| Frontend tests | Passed | `vitest run` (1 passed) |
| Integration tests | Pending | Starts in Phase 2/3 |
| E2E tests | Pending | Phase 7 |
| Docker build | Pending | Phase 7 |
| GitHub Actions | Pending | Running on Phase 1 PR |

## GitHub

- **Branch:** `feat/phase-1-scaffold`
- **Latest commit:** Pending commit
- **Pull request:** Pending
- **Merge status:** Pending

## Deployment

- **Status:** NOT DEPLOYED (server details and secrets not provided; deployment jobs remain disabled).

## Known limitations

- Docker / container runtime is not installed on the local macOS host; Docker image builds and Compose smoke tests will be verified in GitHub Actions.
