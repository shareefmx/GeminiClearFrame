# Changelog

All notable changes to **GeminiClearFrame** are documented in this file.

## [Unreleased]

### Added
- Pending changes for the next release.

## [0.1.0] - 2027-01-01

### Added
- **React + TypeScript + Vite Media Studio (`frontend/` -> `clearframe/web/`)**:
  - Multi-workspace shell inspired by Linear/Raycast/Vercel with Light & Dark themes persisted locally and in settings.
  - Dedicated workspaces: **Dashboard**, **Image Studio**, **Video Studio**, **Batch Processing**, **Media Enhancement**, **Metadata Inspector**, **Processing History**, **Settings & System Diagnostics**, and **About**.
  - Interactive Before/After comparison slider & side-by-side viewer with zoom (`50%–400%`), pan, reset, and detected watermark bounding-box overlay.
  - Synchronized dual video players (`Sync play both`, `Restart both`, `-1f`/`+1f` frame step) and live stream telemetry.
- **Modular Watermark Detection & Restoration Engine (`clearframe/watermark/`)**:
  - Independent normalized cross-correlation (NCC) + edge gradient alignment scorer with canonical and corner-constrained multi-scale profiles.
  - Modular reverse alpha blending, OpenCV Telea/Navier-Stokes inpainting, edge-aware cleanup, and post-restoration boundary continuity validation.
  - Confidence gating that skips uncertain regions without modifying media and exposes full numeric evidence.
- **AI Provenance & Metadata Inspector (`clearframe/metadata.py`)**:
  - Pure-Python C2PA / JUMBF structural scanner (JPEG `APP11`, PNG `caBX`, ISO BMFF `uuid`/`jumb`), EXIF, XMP, IPTC, and visible corner marker analysis.
  - Selective privacy controls (`strip_gps`, `strip_device_ids`, `strip_camera_details`, `strip_personal`, `strip_location`) with C2PA signature protection and explicit invalidation confirmation.
- **Modular FastAPI Architecture (`clearframe/routers/`)**:
  - Organized routers (`system`, `media`, `metadata`, `jobs`) supporting staged uploads, batch job grouping, ZIP exports, queue pause/resume, real `Popen` job cancellation, and OS file manager reveal.
  - Hardened localhost security with `Host`, `Origin`, `Referer`, `Sec-Fetch-Site`, and `X-CSRF-Token` validation.
- **Media Editor Upgrades (`clearframe/media_editor.py`)**:
  - Added EV exposure adjustment, custom normalized crop (`crop_x/y/w/h`), ICC profile preservation, configurable JPEG/WebP quality, video codec selection (`h264`, `hevc`, `vp9`, `copy`), smart audio stream copy (`-c:a copy` when compatible), and atomic staging file writes.
