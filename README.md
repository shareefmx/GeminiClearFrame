<div align="center">

<img src="assets/logo.png" alt="GeminiClearFrame Logo" width="148" />

<h1>GeminiClearFrame</h1>

<p><strong>Clean frames. Crisp resolution.</strong></p>

<p>A local, offline-first desktop media workbench and CLI for removing visible corner watermarks and scaling images and videos to 480p, 720p, 1080p, and 2160p (4K)—for macOS, Windows, and Linux.</p>

<p>
  <img src="https://img.shields.io/badge/Stack-Python%203.11%2B%20%7C%20FastAPI%20%7C%20Pillow%20%7C%20FFmpeg-4f46e5?style=flat-square" alt="Stack" />
  <img src="https://img.shields.io/badge/release-v0.1.0-7c3aed?style=flat-square" alt="Version v0.1.0" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2563eb?style=flat-square" alt="MIT License" /></a>
  <a href="https://github.com/shareefmx/GeminiClearFrame/actions/workflows/ci.yml"><img src="https://github.com/shareefmx/GeminiClearFrame/actions/workflows/ci.yml/badge.svg" alt="CI Quality & Tests" /></a>
</p>

<p>
  <img src="https://img.shields.io/badge/macOS-Apple%20Silicon%20%7C%20Intel-0f172a?style=flat-square&logo=apple&logoColor=white" alt="macOS" />
  <img src="https://img.shields.io/badge/Windows-x64-0f172a?style=flat-square&logo=windows&logoColor=white" alt="Windows" />
  <img src="https://img.shields.io/badge/Linux-x64-0f172a?style=flat-square&logo=linux&logoColor=white" alt="Linux" />
</p>

<p>
  <a href="#before--after">Before &amp; After</a> ·
  <a href="#features">Features</a> ·
  <a href="#quick-start">Quick Start</a> ·
  <a href="#output-resolution">Output Resolution</a> ·
  <a href="#cli-reference">CLI Reference</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#responsible-use">Responsible Use</a>
</p>

</div>

---

## Features

- **Zero Node Build Step:** FastAPI serves a clean, responsive Light/Dark vanilla HTML/CSS/JS studio on one localhost port (`127.0.0.1:8787`).
- **One-Command Global Launcher:** Run `geminiclearframe` (or `clearframe`) from any directory to verify engines, start the local server, wait for `/api/health`, and open the dashboard.
- **Three Processing Modes:**
  - **Watermark:** Clean visible corner marks from images (`JPG`, `PNG`, `WebP`, `BMP`, up to 100 MB) and videos (`MP4`, `MOV`, `MKV`, up to 2 GB, original audio preserved).
  - **Clean + Scale:** Remove the visible corner mark first, then scale to your chosen output resolution (`Original`, `480p`, `720p`, `1080p`, `2160p 4K`).
  - **Scale Only:** Resize images or videos directly to `480p`, `720p`, `1080p`, or `2160p 4K` via **Pillow** (`LANCZOS`) and **FFmpeg** (`lanczos`) without requiring a watermark.
- **Interactive Workspace:** Interactive image Before/After comparison slider, side-by-side video playback, probed input/output media dimensions, and a live SSE streaming log modal.
- **Persistent Queue & EXIF/XMP Safety:** SQLite-backed history with search, filtering, sorting, retry, and deletion. Originals are never overwritten, and EXIF/XMP tags are preserved and editable.
- **Pinned Engine Integrity:** Processing binaries are stored per OS in your user data folder and verified against pinned SHA-256 checksums before installation.

---

## Before & After

### Image Comparison

| Before (With Watermark) | After (Cleaned by GeminiClearFrame) |
| :---: | :---: |
| <img src="assets/image-before.jpg" alt="Image 1 before watermark removal" width="420" /> | <img src="assets/image-after.jpg" alt="Image 1 after watermark removal" width="420" /> |
| <img src="assets/image2-before.jpg" alt="Image 2 before watermark removal" width="420" /> | <img src="assets/image2-after.jpg" alt="Image 2 after watermark removal" width="420" /> |

### Video Comparison (10s Preview)

| Before (With Watermark) | After (Cleaned by GeminiClearFrame) |
| :---: | :---: |
| <img src="assets/video-before.gif" alt="Landscape 10-second video before watermark removal" width="420" /> | <img src="assets/video-after.gif" alt="Landscape 10-second video after watermark removal" width="420" /> |
| <img src="assets/video2-before.gif" alt="Vertical 10-second video before watermark removal" width="260" /> | <img src="assets/video2-after.gif" alt="Vertical 10-second video after watermark removal" width="260" /> |

---

## Quick Start

Requires **Python 3.11+** and [`uv`](https://docs.astral.sh/uv/) or [`pipx`](https://pipx.pypa.io/). Optional: install `ffmpeg` (for video editing/upscaling) and `exiftool` (for full EXIF/XMP editing).

### 1. Install globally (one time)

```bash
git clone https://github.com/shareefmx/GeminiClearFrame.git && cd GeminiClearFrame
uv tool install .
```

*(Or using `pipx`: `pipx install .` — make sure `~/.local/bin` is in your `PATH`.)*

### 2. Start Frontend + Backend with one command

Run from **any folder** in your terminal:

```bash
geminiclearframe
```

*(Aliases `geminiclearframe start`, `clearframe`, and `clearframe start` all work identically.)*

1. Verifies (or downloads and SHA-256 checks) the local processing engines into your OS user data directory.
2. Starts the **FastAPI backend** and **web dashboard** on `http://127.0.0.1:8787` (or the next free localhost port).
3. Waits for `/api/health` and opens the dashboard in your browser.
4. Reuses the active instance if already running instead of spawning duplicates.

Press `Ctrl+C` in the terminal—or run `geminiclearframe stop` from another tab—to shut down cleanly.

---

## Output Resolution

Scale images or videos cleanly in **Clean + Scale** or **Scale Only** mode while preserving aspect ratio (supporting both landscape and vertical media) and audio:

| Resolution | Target Short Edge | Example (16:9) | Example (9:16) | Backend Engine |
|---|---|---|---|---|
| `Original` | Unchanged | Source size | Source size | — |
| `480p` | `480px` | `854 × 480` | `480 × 854` | Pillow (`LANCZOS`) / FFmpeg (`lanczos`) |
| `720p` | `720px` | `1280 × 720` | `720 × 1280` | Pillow (`LANCZOS`) / FFmpeg (`lanczos`) |
| `1080p` | `1080px` | `1920 × 1080` | `1080 × 1920` | Pillow (`LANCZOS`) / FFmpeg (`lanczos`) |
| `2160p 4K` | `2160px` | `3840 × 2160` | `2160 × 3840` | Pillow (`LANCZOS`) / FFmpeg (`lanczos`) |

*(The backend `clearframe/media_editor.py` module and `/api/jobs` API also expose optional clarity, color, aspect crop, rotate/flip, clip trim, speed, and format options programmatically.)*

---

## CLI Reference

| Command / Flag | Description |
|---|---|
| `geminiclearframe` / `geminiclearframe start` | Verify engines and launch backend + frontend on `127.0.0.1:8787` (also aliased as `clearframe`) |
| `geminiclearframe --port 9000` | Prefer a custom localhost port |
| `geminiclearframe --no-browser` | Start backend + frontend without opening a browser tab |
| `geminiclearframe setup` | Pre-download and SHA-256 verify processing engines (`--force` to reinstall) |
| `geminiclearframe doctor` | Check Python, user data folder, engines, Pillow, FFmpeg, ExifTool, and port availability |
| `geminiclearframe stop` | Gracefully stop a running GeminiClearFrame server instance |
| `geminiclearframe --version` | Print installed GeminiClearFrame version |

---

## Architecture

- **100% Localhost Bound:** Enforces `127.0.0.1` / `localhost` / `::1` `Host`, `Origin`, and `Referer` checks on every request.
- **Worker Isolation:** SQLite (WAL mode) queue backed by a 2-worker image pool and a 1-worker sequential video pool.
- **OS User Data Storage (never written to your working directory):**
  - **macOS:** `~/Library/Application Support/GeminiClearFrame`
  - **Linux:** `~/.local/share/GeminiClearFrame` (or `$XDG_DATA_HOME/GeminiClearFrame`)
  - **Windows:** `%LOCALAPPDATA%\GeminiClearFrame`

---

## Project Structure

```text
GeminiClearFrame/
├── assets/
│   ├── logo.png              # Project logo
│   ├── image-before.jpg      # Sample image 1 with corner watermark
│   ├── image-after.jpg       # Cleaned sample image 1
│   ├── image2-before.jpg     # Sample image 2 with corner watermark
│   ├── image2-after.jpg      # Cleaned sample image 2
│   ├── video-before.gif      # 10s landscape video comparison (before)
│   ├── video-after.gif       # 10s landscape video comparison (after)
│   ├── video2-before.gif     # 10s vertical video comparison (before)
│   └── video2-after.gif      # 10s vertical video comparison (after)
├── clearframe/
│   ├── cli.py                # Global CLI launcher (`geminiclearframe` / `clearframe`)
│   ├── config.py             # OS user data paths & settings defaults
│   ├── engines.py            # SHA-256 engine installer, runner & EXIF/XMP metadata helpers
│   ├── media_editor.py       # Pillow & FFmpeg 480p-2160p scaling & media enhancement backend
│   ├── jobs.py               # SQLite job persistence & image/video worker pools
│   ├── server.py             # FastAPI REST + SSE backend & static dashboard host
│   └── web/                  # Vanilla HTML/CSS/JS dashboard + logo assets
├── tests/                    # Unit, security, CLI, media editor & API integration tests
├── engines.json              # Pinned per-OS engine URLs & SHA-256 checksums
└── pyproject.toml            # Package metadata, dependencies & tooling config
```

---

## Development & Verification

```bash
# Run tests, formatting check, and linter inside the project virtualenv
.venv/bin/pytest -v
.venv/bin/ruff format --check clearframe tests
.venv/bin/ruff check

# Reinstall the global `geminiclearframe` / `clearframe` CLI after local edits
uv tool install --force .
```

---

## Troubleshooting

- **Missing or corrupted engine binary:** Run `geminiclearframe doctor` followed by `geminiclearframe setup --force`.
- **Job finished as `skipped` (Exit 1):** No visible corner mark crossed the confidence threshold (`0.25`). Switch to **Scale Only** mode to change output resolution directly, or expand **Watermark Engine Options** to adjust threshold, enable `--legacy`, set a custom `--region`, or `--force`.
- **Port `8787` already in use:** GeminiClearFrame automatically binds the next free localhost port (`8788`, `8789`, ...) or accepts `--port <N>`.

---

## Responsible Use

- Use GeminiClearFrame **only on images and videos you created or have explicit permission to edit**.
- GeminiClearFrame processes visible corner marks only and **never removes or alters invisible watermarks** such as SynthID.
- Do not use processed outputs to misrepresent provenance or violate platform/creator terms.

---

## License

Built by **Muhammed Shareef M** ([shareefmottath.tech](https://shareefmottath.tech) · [@shareefmx](https://github.com/shareefmx)) under the [MIT License](LICENSE).
