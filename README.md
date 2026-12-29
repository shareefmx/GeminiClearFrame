# GeminiClearFrame

Local, offline desktop workbench and CLI for removing visible corner watermarks from images and videos you created or have permission to edit. Built by **Muhammed Shareef M** ([shareefmottath.tech](https://shareefmottath.tech) · [@shareefmx](https://github.com/shareefmx)).

![GeminiClearFrame Dashboard Preview](assets/preview.svg)

---

## Features

- **Zero Node Build Step:** FastAPI backend serves the clean, responsive vanilla HTML/CSS/JS dashboard on one localhost port (`127.0.0.1:8787`).
- **One-Command Global Launcher:** Run `geminiclearframe` (or `clearframe`) from any directory to verify engines, launch the local server, wait for `/api/health`, and open the dashboard.
- **Image & Video Support:**
  - **Images:** JPG, JPEG, PNG, WebP, BMP (up to 100 MB, 2-worker image queue).
  - **Videos:** MP4, MOV, MKV (up to 2 GB, processed 1 video at a time with original audio preserved).
- **Interactive Workspace:** 3-column layout with collapsed advanced options, interactive image before/after slider, video player comparison, and live SSE processing log modal.
- **Persistent Queue & History:** SQLite-backed job queue with search, filter, sort, pagination, retry, and deletion confirmation.
- **Metadata & Original Safety:** Never overwrites original files; preserves source EXIF and XMP metadata where the output format permits, and lets you inspect or enter custom Title, Author, Copyright, and Comment metadata on cleaned outputs.
- **Pinned Engine Integrity:** Engine executables are stored per OS in your user data directory and verified against pinned SHA-256 checksums before installation.

---

## Quick Start (One Command, Anywhere)

Requires **Python 3.11+** and [`uv`](https://docs.astral.sh/uv/) or [`pipx`](https://pipx.pypa.io/).

### 1. Install globally (one time)

```bash
git clone https://github.com/shareefmx/GeminiClearFrame.git && cd GeminiClearFrame
uv tool install .
```

*(Or using `pipx`: `pipx install .`)*

> Make sure your user bin directory (`~/.local/bin` on macOS/Linux) is in `PATH` so `geminiclearframe` and `clearframe` are available from every directory.

### 2. Start Frontend + Backend with one command

Run from **any folder** in your terminal:

```bash
geminiclearframe
```

*(Aliases `geminiclearframe start`, `clearframe`, and `clearframe start` all work identically.)*

That single command does everything automatically:
1. Verifies (or downloads and SHA-256 checks) the local processing engines into your OS user data directory.
2. Starts the **FastAPI backend** and **web frontend dashboard** on `http://127.0.0.1:8787` (or the next free localhost port).
3. Waits for `/api/health` and opens the dashboard directly in your browser.
4. If GeminiClearFrame is already running, running `geminiclearframe` again brings you right back to the active URL instead of spawning duplicate servers.

Press `Ctrl+C` in the terminal—or run `geminiclearframe stop` from another tab—to shut it down cleanly.

---

## CLI Reference

| Command / Flag | Description |
|---|---|
| `geminiclearframe` / `geminiclearframe start` | Verify/install engines if missing, start backend + frontend on `127.0.0.1:8787` (or next free port), and open the browser (also aliased as `clearframe`) |
| `geminiclearframe --port 9000` | Prefer a custom localhost port (also works with `geminiclearframe start --port 9000`) |
| `geminiclearframe --no-browser` | Start backend + frontend without automatically opening a browser tab |
| `geminiclearframe setup` | Pre-download and SHA-256 verify processing engines (`--force` to reinstall) |
| `geminiclearframe doctor` | Check Python, OS user data folder writability, engine checksums, ExifTool, and port availability |
| `geminiclearframe stop` | Gracefully stop a running GeminiClearFrame server instance |
| `geminiclearframe --version` | Print installed GeminiClearFrame version |

Data and outputs are stored exclusively inside your OS user data directory (never inside your current working directory):
- **macOS:** `~/Library/Application Support/GeminiClearFrame`
- **Linux:** `~/.local/share/GeminiClearFrame` (or `$XDG_DATA_HOME/GeminiClearFrame`)
- **Windows:** `%LOCALAPPDATA%\GeminiClearFrame`

---

## Development & Verification

```bash
# Run tests and linter inside the project virtualenv
.venv/bin/pytest
.venv/bin/ruff check

# Reinstall the global `geminiclearframe` / `clearframe` CLI after local code edits
uv tool install --force .
```

*(Optional: install `exiftool`—for example `brew install exiftool` on macOS—to enable full EXIF/XMP metadata inspection and custom metadata editing on processed outputs.)*

---

## Troubleshooting

- **Missing or corrupted engine binary:** Run `geminiclearframe doctor` followed by `geminiclearframe setup --force`.
- **Job finished as `skipped` (Exit 1):** No visible corner mark crossed the confidence threshold (`0.25`). Expand **Advanced Engine Options** in the Workspace to adjust threshold, enable legacy mode (`--legacy`), set a custom region (`--region`), or force processing (`--force`).
- **Port `8787` already in use:** GeminiClearFrame automatically picks the next free localhost port (`8788`, `8789`, ...) or accepts `--port <N>`.

---

## Limitations

- **Visible corner marks only:** GeminiClearFrame processes visible corner marks and **never removes or alters invisible watermarks** such as SynthID.
- **Recompressed or cropped media:** Results can vary on images or videos that were heavily resized, cropped, or re-encoded after creation.

---

## Responsible Use

Use GeminiClearFrame **only on images and videos you created or have explicit permission to edit**. Do not use processed outputs to misrepresent provenance or violate platform/creator terms.

---

## License & Third-Party Notices

- GeminiClearFrame is released under the [MIT License](LICENSE) (`Copyright (c) 2026 Muhammed Shareef M`).
- Third-party copyrights and full license texts for processing binaries and bundled libraries are preserved in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
