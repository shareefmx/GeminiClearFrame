# Reference Repository Analysis

Both reference repositories were cloned locally to the scratch workspace and inspected directly on 2026-12-29.

---

## 1. `allenk/GeminiWatermarkTool`

- **Repository:** https://github.com/allenk/GeminiWatermarkTool
- **License:** MIT License (`Copyright (c) 2024 AllenK (Kwyshell)`).
- **Language & Build:** C++20 (`CMakeLists.txt`, `CMakePresets.json`, `vcpkg.json`).
- **Source Modules Inspected:**
  - `src/core/watermark_detector.hpp` & `src/core/watermark_detector.cpp`
  - `src/core/watermark_engine.hpp` & `src/core/watermark_engine.cpp`
  - `src/core/blend_modes.hpp` & `src/core/blend_modes.cpp`
  - `src/core/ai_denoise.hpp`, `src/core/ai_denoise.cpp`, `src/core/ai_denoise_model.cpp`, `src/core/ncnn_shim.hpp`
  - `src/cli/cli_app.hpp` & `src/cli/cli_app.cpp`
  - `src/gui/` (D3D11 / OpenGL / Vulkan ImGui GUI)
- **Detection Architecture Verified:**
  - Implements a **three-stage detection algorithm** (`WatermarkEngine::detect_watermark`):
    1. **Spatial NCC:** Normalized cross-correlation against calibrated corner alpha maps (`bg_48`, `bg_96`, `bg_b_36`, `bg_b_96`).
    2. **Gradient NCC:** Edge signature correlation (`gradient_score`).
    3. **Variance Analysis:** Texture dampening / variance verification (`variance_score`) yielding a combined `confidence` and bounding `region`.
  - Supports two profiles: **V2** (Gemini 3.5+, small 36x36 / large 96x96 with shifted margins) and **V1** (legacy pre-3.5, 48x48 / 96x96).
  - CLI exit codes: `0` (processed), `1` (skipped — no watermark above threshold), `2` (argument/IO error), with `--legacy`, `--no-legacy`, `--threshold`, and batch directory options.
- **Dependencies:** OpenCV, `spdlog`, `vcpkg`, optional `ncnn` + Vulkan (`ENABLE_AI_DENOISE`, `ENABLE_VULKAN`), D3D11 (Windows only).
- **MediaLens Integration Strategy:**
  - MediaLens integrates the **read-only three-stage detection approach** (Spatial NCC + Gradient NCC + Variance Analysis across V1 & V2 corner profiles) in Python (`backend/app/adapters/image_adapter.py`) using OpenCV + NumPy, preserving MIT attribution.
  - If a user supplies a local `GeminiWatermarkTool` binary path (`MEDIALENS_GWT_BIN`), the adapter records binary availability in system status without invoking destructive watermark removal.
  - Reverse alpha-blending removal and FDnCNN inpainting are **not** executed on media in MediaLens so visible attribution watermarks are never stripped or concealed.

---

## 2. `allenk/VeoWatermarkRemover`

- **Repository:** https://github.com/allenk/VeoWatermarkRemover
- **License / Distribution:** Standalone companion repository containing `README.md`, `artworks/`, and `.github/` only. **No C++ or Python source code is published in the Git repository**; prebuilt binaries (`GeminiWatermarkTool-Video`) are distributed via GitHub Releases (`v0.6.1-demo`, `v0.6.2`).
- **Documented Capabilities (from `README.md`):**
  - Supports MP4-to-MP4 processing for Gemini 3.5 diamond watermarks (1080p landscape/portrait, 720p `720p-1` standard 48x48 and `720p-2` compact 44x44) and `--legacy` Veo text watermarks.
  - Uses a **12-frame multi-frame detection probe** across the first 90% of the clip to survive intro fade-ins, plus a smart bottom-right search across frames that requires consensus on corner coordinates.
  - Preserves audio via FFmpeg passthrough and applies optional FDnCNN denoise (Vulkan GPU with CPU fallback).
- **Platform & Source Limitations:**
  - Because `VeoWatermarkRemover` does not ship buildable source code in its Git tree and distributes release binaries externally, it cannot be compiled from source in CI or inside our multi-arch Docker build.
- **MediaLens Integration Strategy:**
  - Implemented a verified local **Video Analysis Adapter** (`backend/app/adapters/video_adapter.py`) powered by `ffprobe`, `ffmpeg`, and OpenCV that performs:
    - Full container/stream/audio/FPS/codec inspection via `ffprobe`.
    - Read-only multi-frame probing (up to 12 frames across the video) and bottom-right consensus matching for both Gemini 3.5 diamond and legacy Veo text marks.
    - Optional detection of a user-installed `GeminiWatermarkTool-Video` binary (`MEDIALENS_VEO_BIN`) in System Status (never invoked for watermark stripping).
