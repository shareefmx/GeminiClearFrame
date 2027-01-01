# Contributing to GeminiClearFrame

Thank you for your interest in contributing to **GeminiClearFrame**!

## Development Prerequisites

- **Python 3.11+** (`uv` or `pip` virtualenv)
- **Node.js 20+** and `npm` (required **only** when developing or rebuilding the React + TypeScript UI in `frontend/`; end users installing the Python package do not need Node.js)
- **FFmpeg / FFprobe** (required for video processing & test coverage)
- **ExifTool** (optional; pure-Python EXIF/XMP/IPTC/C2PA inspection is built in)

## Local Setup

```bash
git clone https://github.com/shareefmx/GeminiClearFrame.git
cd GeminiClearFrame

# Backend environment
uv venv .venv
uv pip install -e ".[dev]"

# Frontend development & production bundle
cd frontend
npm ci
npm run build
cd ..
```

## Verification Checklist

Before opening a pull request, verify all backend and frontend checks pass:

```bash
.venv/bin/pytest -v
.venv/bin/ruff format --check clearframe tests
.venv/bin/ruff check clearframe tests

cd frontend
npm run typecheck
npm test
npm run build
```

## Pull Request Guidelines

- Create a focused branch (`feat/...`, `fix/...`, `docs/...`) and sign off commits with `git commit -s` (DCO).
- Keep backend processing local-first, offline-capable, and bound strictly to localhost (`127.0.0.1` / `localhost` / `::1`).
- Never overwrite original user media or silently destroy C2PA Content Credentials.
- Never alter or remove invisible provenance signals such as SynthID.
- Add regression tests for every bug fix and new API/CLI capability.
- Rebuild `clearframe/web/` via `npm run build` inside `frontend/` whenever modifying React/TypeScript/CSS sources.
