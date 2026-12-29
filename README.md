# ClearFrame

Local, offline desktop workbench and CLI for removing visible corner watermarks from images and videos you created or have permission to edit. Built by **Muhammed Shareef M** ([shareefmottath.tech](https://shareefmottath.tech) · [@shareefmx](https://github.com/shareefmx)).

![ClearFrame Dashboard Preview](assets/preview.svg)

---

## Features

- **Zero Node Build Step:** FastAPI backend serves the clean, responsive vanilla HTML/CSS/JS dashboard on one localhost port (`127.0.0.1:8787`).
- **One-Command Global Launcher:** Run `clearframe` from any directory to verify engines, launch the local server, wait for `/api/health`, and open the dashboard.
- **Image & Video Support:**
  - **Images:** JPG, JPEG, PNG, WebP, BMP (up to 100 MB, 2-worker image queue).
  - **Videos:** MP4, MOV, MKV (up to 2 GB, processed 1 video at a time with original audio preserved).
- **Interactive Workspace:** 3-column layout with collapsed advanced options, interactive image before/after slider, video player comparison, and live SSE processing log modal.
- **Persistent Queue & History:** SQLite-backed job queue with search, filter, sort, pagination, retry, and deletion confirmation.
- **Metadata & Original Safety:** Never overwrites original files; preserves source EXIF and XMP metadata where the output format permits.
- **Pinned Engine Integrity:** Engine executables are stored per OS in your user data directory and verified against pinned SHA-256 checksums before installation.

---

## Install in Two Commands

Requires **Python 3.11+** and [`pipx`](https://pipx.pypa.io/) (or `uv tool install`):

```bash
git clone https://github.com/shareefmx/ClearFrame.git && cd ClearFrame
pipx install .
```

*(Alternatively, with `uv`: `uv tool install .`)*

---

## Usage

Run from **any folder** in your terminal:

```bash
clearframe
```

On first launch, ClearFrame automatically downloads and SHA-256 verifies the pinned processing binaries for your OS into your user application data directory, starts `http://127.0.0.1:8787`, and opens your browser.

---

## CLI Reference

| Command / Flag | Description |
|---|---|
| `clearframe` | Verify/install engines if missing, start server on `127.0.0.1:8787` (or next free port), open browser |
| `clearframe --port 9000` | Prefer a custom localhost port |
| `clearframe --no-browser` | Start server without automatically opening the browser |
| `clearframe setup` | Pre-download and SHA-256 verify processing engines (`--force` to reinstall) |
| `clearframe doctor` | Check Python, OS user data folder writability, engine checksums, and port availability |
| `clearframe stop` | Gracefully stop a running ClearFrame server instance |
| `clearframe --version` | Print installed ClearFrame version |

Data and outputs are stored exclusively inside your OS user data directory:
- **macOS:** `~/Library/Application Support/ClearFrame`
- **Linux:** `~/.local/share/ClearFrame` (or `$XDG_DATA_HOME/ClearFrame`)
- **Windows:** `%LOCALAPPDATA%\ClearFrame`

---

## Troubleshooting

- **Missing or corrupted engine binary:** Run `clearframe doctor` followed by `clearframe setup --force`.
- **Job finished as `skipped` (Exit 1):** No visible corner mark crossed the confidence threshold (`0.25`). Expand **Advanced Engine Options** in the Workspace to adjust threshold, enable legacy mode (`--legacy`), set a custom region (`--region`), or force processing (`--force`).
- **Port `8787` already in use:** ClearFrame automatically picks the next free localhost port (`8788`, `8789`, ...) or accepts `--port <N>`.

---

## Limitations

- **Visible corner marks only:** ClearFrame processes visible corner marks and **never removes or alters invisible watermarks** such as SynthID.
- **Recompressed or cropped media:** Results can vary on images or videos that were heavily resized, cropped, or re-encoded after creation.

---

## Responsible Use

Use ClearFrame **only on images and videos you created or have explicit permission to edit**. Do not use processed outputs to misrepresent provenance or violate platform/creator terms.

---

## License & Third-Party Notices

- ClearFrame is released under the [MIT License](LICENSE) (`Copyright (c) 2026 Muhammed Shareef M`).
- Third-party copyrights and full license texts for processing binaries and bundled libraries are preserved in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
