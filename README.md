<div align="center">

<br />

<img src="assets/logo.png" alt="GeminiClearFrame Logo" width="136" />

<h1>GeminiClearFrame</h1>

<p><strong>Clean frames. Crisp resolution.</strong></p>

<p>
  A local, offline-first desktop media editing studio and CLI for authorized visible corner watermark restoration, OpenCV &amp; FFmpeg pixel enhancement, 480p–2160p (4K) resolution scaling, batch workflows, and C2PA / EXIF / XMP / IPTC provenance inspection.
</p>

<p>
  <img src="https://img.shields.io/badge/Stack-Python%203.11%2B%20%7C%20FastAPI%20%7C%20React%20%7C%20TypeScript-4f46e5?style=flat-square" alt="Stack" />
  <img src="https://img.shields.io/badge/Media-OpenCV%20%7C%20Pillow%20%7C%20FFmpeg-6366f1?style=flat-square" alt="Media Engines" />
  <img src="https://img.shields.io/badge/release-v0.1.0-7c3aed?style=flat-square" alt="Version v0.1.0" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2563eb?style=flat-square" alt="MIT License" /></a>
  <a href="https://github.com/shareefmx/GeminiClearFrame/actions/workflows/ci.yml"><img src="https://github.com/shareefmx/GeminiClearFrame/actions/workflows/ci.yml/badge.svg" alt="GeminiClearFrame CI" /></a>
</p>

<p>
  <img src="https://img.shields.io/badge/macOS-Apple%20Silicon%20%7C%20Intel-0f172a?style=flat-square&logo=apple&logoColor=white" alt="macOS" />
  <img src="https://img.shields.io/badge/Windows-x64-0f172a?style=flat-square&logo=windows&logoColor=white" alt="Windows" />
  <img src="https://img.shields.io/badge/Linux-x64-0f172a?style=flat-square&logo=linux&logoColor=white" alt="Linux" />
</p>

<p>
  <a href="#screenshots">Screenshots</a> ·
  <a href="#feature-overview">Features</a> ·
  <a href="#before--after">Before &amp; After</a> ·
  <a href="#quick-start">Quick Start</a> ·
  <a href="#cli-reference">CLI</a> ·
  <a href="#api-reference">API</a> ·
  <a href="#responsible-use">Responsible Use</a>
</p>

</div>

---

## Feature Overview

- **Zero-Runtime-Node Installed Experience:** A prebuilt **React + TypeScript + Vite** studio UI is bundled directly inside the Python package and served locally by **FastAPI** on `http://127.0.0.1:8787`. End users do **not** need Node.js installed to run `geminiclearframe`.
- **Single-Command Global Launcher:** Run `geminiclearframe` (or `clearframe`) from any directory to verify engines, launch FastAPI, wait for `/api/health`, reuse an existing server instance, and open your browser.
- **Modular Watermark Detection & Restoration:** Combines SHA-256 verified pinned engines (`GeminiWatermarkTool` / `GeminiWatermarkTool-Video`) with an independent Python/OpenCV modular pipeline featuring Normalized Cross-Correlation (NCC), gradient alignment, reverse alpha blending, Telea/Navier-Stokes inpainting, confidence gating, and boundary validation.
- **Image Studio & Video Studio:** Dedicated workspaces for cleaning, scaling (`480p`–`2160p 4K` / `1K`–`4K`), local clarity (`OpenCV LAB CLAHE`, `FFmpeg CAS`, `hqdn3d`, `unsharp`), exposure EV, color/tone, custom crop, aspect crop, rotation, flip, trim, playback speed, codec selection, and smart audio stream copying.
- **AI Provenance & Metadata Inspector:** Structural C2PA / JUMBF scanning (`APP11`, `caBX`, ISO BMFF `uuid`/`jumb`), EXIF, XMP, IPTC, visible corner marker scoring, and selective privacy removal (`GPS`, `device IDs`, `camera details`, `personal`, `location`) with C2PA signature protection.
- **Batch Queue & SQLite History:** Multi-file and folder uploads, shared or per-file modes, queue pause/resume, real subprocess cancellation, live SSE streaming logs, ZIP batch exports, and OS file manager reveal.
- **Light & Dark Studio Themes:** Minimal, responsive interface tested across `1440px`, `1280px`, `1024px`, `768px`, `390px`, and `360px` viewports.

---

## Screenshots

### Dashboard (Dark Mode & Light Mode)

| Dark Studio | Light Studio |
| :---: | :---: |
| <img src="assets/screenshot-dashboard.png" alt="GeminiClearFrame Dashboard Dark Mode" width="460" /> | <img src="assets/screenshot-dashboard-light.png" alt="GeminiClearFrame Dashboard Light Mode" width="460" /> |

### Image Studio Comparison & AI Provenance Inspector

| Interactive Before/After & Watermark Box | AI Provenance & Metadata Inspector |
| :---: | :---: |
| <img src="assets/screenshot-image-studio.png" alt="Image Studio Before and After Comparison" width="460" /> | <img src="assets/screenshot-metadata.png" alt="AI Provenance and Metadata Inspector" width="460" /> |

---

## Image Studio

- **Formats:** `JPG`, `JPEG`, `PNG` (alpha transparency preserved), `WebP`, `BMP` (up to `100 MB` by default).
- **Capabilities:**
  - Visible corner mark inspection (`NCC + gradient alignment`) and restoration (`Pinned Engine`, `Reverse Alpha Blend`, `OpenCV Telea`, `OpenCV Navier-Stokes`).
  - Scaling (`Original`, `480p`, `720p`, `1080p`, `2160p / 4K`, `1K`, `2K`, `4K`) using **Pillow LANCZOS**.
  - Pixel clarity (`Natural`, `Crisp`, `Ultra`, `Vivid`, `Custom`), **OpenCV bilateral edge-preserving denoise**, **LAB CLAHE**, `detailEnhance`, sharpness, brightness, contrast, saturation, **EV exposure (`-2.0` to `+2.0`)**, auto-tone.
  - Normalized custom crop (`crop_x`, `crop_y`, `crop_w`, `crop_h`), aspect ratio crop (`16:9`, `9:16`, `1:1`, `4:5`, `4:3`, `3:2`), rotation (`0°`/`90°`/`180°`/`270°`), horizontal/vertical flip, ICC color profile preservation, and configurable JPEG/WebP quality.
- **Interactive Comparison:** Before/After swipe slider, side-by-side view, `50%–400%` zoom, drag pan, reset zoom, and toggleable detected watermark region overlay.

---

## Video Studio

- **Formats:** `MP4`, `MOV`, `MKV` (up to `2 GB` by default, processed sequentially to prevent RAM/I/O exhaustion).
- **Capabilities:**
  - Automated multi-pass visible watermark cleanup: primary profile, temporal bottom-right stationary diamond locator (`detect_video_diamond_region`), Veo text profiles, multi-scale Snap search (`br:auto --snap`), and `720p-1` / `720p-2` fallbacks.
  - FFmpeg scaling (`480p`–`2160p 4K` Lanczos), adaptive contrast sharpening (`cas`), `hqdn3d` denoise, `eq` exposure/brightness/contrast/saturation/gamma, aspect/custom crop, rotation, flip, start/end trimming, and playback speed (`0.5x`–`2.0x`).
  - Video codec choice (`Auto / H.264`, `HEVC / H.265`, `VP9`, `Stream Copy`), CRF & FFmpeg preset controls, and **smart audio preservation** (`-c:a copy` when compatible at `1.0x` speed, or optional mute).
- **Synchronized Playback:** Dual Original vs. Processed video players with `Sync play both`, `Restart both`, `-1f` / `+1f` stepping, and live FFprobe stream telemetry.

---

## Metadata Inspector & AI Provenance Protection

GeminiClearFrame inspects media headers using pure-Python structural scanners enriched by **ExifTool** when installed:

- **C2PA Content Credentials:** Inspects JPEG `APP11` JUMBF boxes, PNG `caBX` chunks, and ISO BMFF MP4/MOV `uuid`/`jumb` boxes for claim generators and assertion tokens.
- **EXIF, XMP & IPTC:** Reads camera make/model, capture timestamps, GPS IFD coordinates, device serial IDs, XMP namespaces, and IPTC `DigitalSourceType` tags.
- **Visible AI Marker Scan:** Evaluates bottom-right corner patches with NCC and gradient alignment and reports numeric confidence + bounding box evidence.
- **Selective Privacy Controls:** Strip `GPS coordinates`, `Device serial IDs`, `Camera details`, `Personal/Author tags`, or `Location tags` from processed outputs while keeping original metadata snapshots in job history.
- **C2PA Signature Guard:** Editing pixels or altering metadata invalidates cryptographic C2PA signatures. GeminiClearFrame warns with `409 Conflict` and requires explicit user confirmation before modifying C2PA-signed files.
- **Honest Provenance Disclaimers:**
  - Absent metadata or absent visible marks do **not** prove media is non-AI or authentic.
  - Metadata alone does **not** verify cryptographic authenticity.
  - Invisible provenance signals (such as **SynthID**) are **never** detected, altered, or removed.

---

## Resolution Comparison

All resizing uses deterministic **Lanczos** resampling (Pillow for images, FFmpeg for videos) while preserving aspect ratio. Upscaling to `1080p` or `2160p / 4K` improves sharpness and clarity cleanly via local contrast filters, **not** generative AI super-resolution.

| Preset | Rule | Landscape (16:9) | Portrait (9:16) | Engine |
|---|---|---|---|---|
| `Original` | Unchanged | Source dimensions | Source dimensions | — |
| `480p` | Short edge `480 px` | `854 × 480` | `480 × 854` | Pillow / FFmpeg (`lanczos`) |
| `720p` | Short edge `720 px` | `1280 × 720` | `720 × 1280` | Pillow / FFmpeg (`lanczos`) |
| `1080p` | Short edge `1080 px` | `1920 × 1080` | `1080 × 1920` | Pillow / FFmpeg (`lanczos`) |
| `2160p / 4K` | Short edge `2160 px` | `3840 × 2160` | `2160 × 3840` | Pillow / FFmpeg (`lanczos`) |
| `1K` / `2K` / `4K` | Long edge `1024` / `2048` / `4096 px` | `2048 × 1152` (2K) | `1152 × 2048` (2K) | Pillow (`LANCZOS`) |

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

---

## Architecture

- **Backend (`clearframe/`):**
  - `clearframe/server.py` + `clearframe/routers/` (`system`, `media`, `metadata`, `jobs`): FastAPI REST & SSE application locked to `127.0.0.1` / `localhost` / `::1` with `Host`, `Origin`, `Referer`, `Sec-Fetch-Site`, and `X-CSRF-Token` validation.
  - `clearframe/jobs.py`: SQLite WAL queue with schema migrations (`PRAGMA user_version`), bounded image pool (`1–4` configurable), strictly sequential video pool (`1` worker), pause/resume dispatch, `Popen` subprocess cancellation, and startup recovery/temp cleanup.
  - `clearframe/watermark/`: Modular `detector.py` (NCC + gradient scoring), `restorer.py` (reverse alpha blending `(watermarked - alpha * watermark) / (1 - alpha)`, Telea/NS inpainting, boundary validation), and `pipeline.py`.
  - `clearframe/metadata.py`: Pure-Python C2PA/JUMBF, EXIF, XMP, IPTC scanner and selective privacy scrubber + ExifTool integration.
  - `clearframe/media_editor.py`: Pillow + OpenCV + FFmpeg editing and scaling pipelines with atomic staging writes.
- **Frontend (`frontend/` -> `clearframe/web/`):** React 19, TypeScript, Vite 6, Lucide Icons, compiled to static assets inside `clearframe/web/` so Python serves the complete UI offline without Node.js at runtime.
- **OS User Data Storage (never written to your working directory):**
  - **macOS:** `~/Library/Application Support/GeminiClearFrame`
  - **Linux:** `~/.local/share/GeminiClearFrame` (or `$XDG_DATA_HOME/GeminiClearFrame`)
  - **Windows:** `%LOCALAPPDATA%\GeminiClearFrame`

---

## Requirements

### End-User Runtime
- **Python 3.11+**
- [`uv`](https://docs.astral.sh/uv/) or [`pipx`](https://pipx.pypa.io/) (or `pip`)
- **FFmpeg & FFprobe** (required for video editing, scaling, and temporal diamond detection)
- **ExifTool** *(optional — pure-Python EXIF/XMP/IPTC/C2PA inspection and JPEG EXIF preservation work without it; ExifTool adds full multi-format tag writing)*
- **Note:** **Node.js is NOT required** to install or run GeminiClearFrame. Node.js 20+ is only needed for frontend development or rebuilding `frontend/`.

---

## Installation & Quick Start

### 1. Install globally

```bash
git clone https://github.com/shareefmx/GeminiClearFrame.git
cd GeminiClearFrame
uv tool install .
```

*(Or with `pipx`: `pipx install .` — ensure `~/.local/bin` is on your `PATH`.)*

### 2. Launch the studio from any directory

```bash
geminiclearframe
```

*(Aliases `geminiclearframe start`, `clearframe`, and `clearframe start` work identically.)*

1. Verifies Python, local data paths, and SHA-256 integrity of processing engines.
2. Starts FastAPI and serves the prebuilt React Studio on `http://127.0.0.1:8787` (or next free localhost port).
3. Waits for `/api/health` and opens your browser.
4. Reuses an existing running instance instead of spawning duplicates.

Press `Ctrl+C` or run `geminiclearframe stop` to shut down cleanly.

---

## CLI Reference

| Command / Flag | Description |
|---|---|
| `geminiclearframe` / `clearframe` | Verify engines and launch backend + React Studio on `127.0.0.1:8787` |
| `geminiclearframe start --port 9000` | Start using a custom preferred localhost port |
| `geminiclearframe --no-browser` | Launch server without opening a browser tab |
| `geminiclearframe setup [--force]` | Pre-download and SHA-256 verify pinned engines |
| `geminiclearframe doctor` | Inspect Python, disk free space, Pillow, OpenCV, FFmpeg, FFprobe, ExifTool, SQLite, Web UI, and engine status |
| `geminiclearframe stop` | Verify identity via `/api/health` and gracefully terminate a running server |
| `geminiclearframe --version` | Print installed version |

---

## Supported Formats & Processing Engines

- **Images:** `JPG`, `JPEG`, `PNG`, `WebP`, `BMP` (up to `100 MB`).
- **Videos:** `MP4`, `MOV`, `MKV` (up to `2 GB`).
- **Pinned Engines (`engines.json`):**
  - Image engine: `GeminiWatermarkTool` (`v0.3.2`, MIT License) — macOS Universal (`arm64`/`x86_64`), Linux `x86_64`, Windows `x86_64`.
  - Video engine: `GeminiWatermarkTool-Video` (`v0.6.5-demo`, MIT License) — macOS Universal (`arm64`/`x86_64`), Linux `x86_64`, Windows `x86_64`.
  - Every archive is verified against a pinned **SHA-256** digest and unpacked with Zip-Slip path checks before `chmod 0700` and macOS quarantine clearing.

---

## Configuration

Settings persist to `settings.json` inside your OS user data folder and are configurable via the **Settings** view or `POST /api/settings`:

- **App defaults:** `theme`, `default_resolution`, `default_output_format`, `output_folder`, `image_quality` (`50–100`), `video_crf` (`12–35`), `ffmpeg_preset`, `image_concurrency` (`1–4`), `preserve_c2pa`, `strip_gps_by_default`, `auto_clean_temp`.
- **Image & Video engine options:** confidence thresholds, denoise modes, sigma, strength, region overrides, snap search, legacy/no-legacy pinning, ML intensity assist, CPU fallback.
- **Environment override:** set `GEMINICLEARFRAME_DATA_DIR` to point storage/DB/engines to a custom location (used for testing or portable setups).

---

## API Reference

FastAPI exposes interactive OpenAPI docs at `/docs` when running locally:

| Area | Endpoints |
|---|---|
| **System** | `GET /api/health`, `GET /api/system/info`, `GET /api/system/engines`, `POST /api/system/cleanup`, `POST /api/engines/reinstall`, `GET/POST /api/settings` |
| **Media & Processing** | `POST /api/media/upload`, `GET /api/media/{id}/preview`, `POST /api/media/inspect`, `POST /api/watermark/inspect`, `POST /api/images/process`, `POST /api/videos/process`, `POST /api/jobs` |
| **Jobs & Queue** | `GET /api/jobs`, `GET /api/jobs/{id}`, `POST /api/jobs/{id}/cancel`, `POST /api/jobs/{id}/retry`, `DELETE /api/jobs/{id}`, `GET /api/jobs/{id}/events` (SSE), `GET /api/jobs/{id}/input`, `GET /api/jobs/{id}/output`, `GET /api/jobs/{id}/info`, `POST /api/jobs/{id}/enhance`, `POST /api/jobs/{id}/reveal`, `POST /api/queue/pause`, `POST /api/queue/resume` |
| **Batches & History** | `POST /api/batches`, `GET /api/batches`, `GET /api/batches/{id}`, `POST /api/batches/{id}/cancel`, `POST /api/batches/{id}/retry`, `GET /api/batches/{id}/export`, `GET /api/history`, `GET /api/history/search`, `GET/POST /api/export` |
| **Metadata & Provenance** | `GET/POST /api/jobs/{id}/metadata`, `GET/POST /api/metadata/inspect`, `POST /api/metadata/edit` |

---

## Development Setup

**Node.js 20+** is required **only** when developing or rebuilding the React frontend in `frontend/`. End users installing via `uv tool install .` or `pip` do not need Node.js.

```bash
git clone https://github.com/shareefmx/GeminiClearFrame.git
cd GeminiClearFrame

# Python backend virtualenv
uv venv .venv
uv pip install -e ".[dev]"

# React + TypeScript frontend
cd frontend
npm ci
npm run build   # compiles production bundle into clearframe/web/
```

For hot-reloading UI development, run the FastAPI backend (`uv run geminiclearframe --no-browser`) in one terminal and `cd frontend && npm run dev` in another (Vite proxies `/api` to `127.0.0.1:8787`).

---

## Testing

```bash
# Backend tests, formatting & linter
.venv/bin/pytest -v
.venv/bin/ruff format --check clearframe tests
.venv/bin/ruff check clearframe tests

# Frontend TypeScript check, Vitest unit tests & production build
cd frontend
npm run typecheck
npm test
npm run build
```

---

## Troubleshooting

- **Missing or corrupted engine binary:** Run `geminiclearframe doctor` then `geminiclearframe setup --force`.
- **Job finished as `Skipped`:** No visible corner mark exceeded the confidence threshold (`0.25`). Switch to **Enhance Only** mode for direct scaling/clarity, inspect confidence scores in **Metadata Inspector**, or adjust threshold / custom region / restoration method in **Watermark Engine Options**.
- **Video scaling fails:** Confirm `ffmpeg` and `ffprobe` are available on `PATH` using `geminiclearframe doctor`.
- **Port `8787` busy:** GeminiClearFrame automatically binds the next available port (`8788`, `8789`, ...) or accepts `--port <N>`.

---

## Security

- Binds strictly to `127.0.0.1` and enforces localhost `Host`, `Origin`, `Referer`, `Sec-Fetch-Site`, and `X-CSRF-Token` validation.
- Pinned engine archives are SHA-256 verified and extracted with Zip-Slip path traversal checks before execution.
- See [SECURITY.md](SECURITY.md) to report vulnerabilities privately.

---

## Responsible Use

- Process **only images and videos you created or have explicit permission to edit**.
- GeminiClearFrame addresses visible corner overlays only and **never detects, alters, or removes invisible watermarks** such as SynthID.
- Do not use processed outputs to misrepresent media provenance or violate platform/creator terms.

---

## Third-Party Licenses & Acknowledgments

- **Pinned Watermark Engines:** [`allenk/GeminiWatermarkTool`](https://github.com/allenk/GeminiWatermarkTool) & `VeoWatermarkRemover` (MIT License, Copyright (c) 2024 AllenK (Kwyshell)).
- **Core Libraries:** FastAPI (MIT), Pillow (HPND), OpenCV (Apache 2.0), NumPy (BSD), FFmpeg (LGPL/GPL), ExifTool (Perl Artistic/GPL), React & Lucide Icons (MIT / ISC).
- Inspired in workflow and provenance awareness by `allenk/GeminiWatermarkTool` and `osp.fyi/remove-ai-watermarks`.

---

## Contributing & Roadmap

Contributions are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md).

**Roadmap:**
- Optional hardware-accelerated video encoders (`VideoToolbox` / `NVENC` / `VAAPI`) with automatic software fallback.
- Interactive visual drag-to-crop marquee overlay in Image Studio.
- Standalone signed release wheels & PyPI distribution.

---

## License & Author

Licensed under the [MIT License](LICENSE).

Built by **Muhammed Shareef M** ([shareefmottath.tech](https://shareefmottath.tech) · [@shareefmx](https://github.com/shareefmx)).
