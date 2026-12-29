# MediaLens Installation Guide

> *Understand Your Media. Protect Your Privacy. Preserve Its Provenance.*

This guide covers local development setup on **macOS**, **Linux**, and **Windows**, as well as containerised deployment via **Docker Compose**.

---

## System Requirements

- **Python** 3.12+
- **Node.js** 22+ and npm
- **ExifTool** (`exiftool` CLI in `PATH`)
- **FFmpeg & FFprobe** (`ffmpeg` and `ffprobe` CLIs in `PATH`)
- **Docker** + **Docker Compose v2** (optional, for containerised execution)

---

## Option 1: Single-Command Local CLI (`medialens`)

After installing system requirements (`python3.12`, `node`, `exiftool`, `ffmpeg`):

```bash
git clone https://github.com/shareefmx/ProvLog.git
cd ProvLog
./scripts/install-cli.sh
```

Now run `medialens` from **anywhere** in your terminal (or `./start.sh` inside the repo) to migrate SQLite, launch both backend and frontend together, and open `http://127.0.0.1:5173`:

```bash
medialens
```

Optional flags: `medialens --no-open`, `medialens --backend-port 8010`, `medialens --frontend-port 5174`, `medialens --help`. Ensure `~/.local/bin` is on your `PATH`.

---

## Option 2: Docker Compose

Docker builds the frontend Nginx container and Python 3.12 backend container with ExifTool, FFmpeg, FFprobe, OpenCV, Pillow, and `c2pa-python` pre-installed.

```bash
git clone https://github.com/shareefmx/ProvLog.git
cd ProvLog
docker compose up --build
```

- **Web UI:** http://127.0.0.1:8080
- **Backend API:** http://127.0.0.1:8000/api/health
- **Persistent Volume:** `provlog_data` mounted at `/data` (SQLite database, uploads, cleaned outputs, sampled frames)

To run the single unified image instead:

```bash
docker build -t medialens .
docker run --rm -p 127.0.0.1:8000:8000 -v medialens_data:/data medialens
```

---

## Option 2: macOS (Apple Silicon / Intel)

1. Install system tools via Homebrew:
   ```bash
   brew install python@3.12 node@22 exiftool ffmpeg
   ```
2. Create and activate the Python virtual environment:
   ```bash
   git clone https://github.com/shareefmx/ProvLog.git
   cd ProvLog
   python3.12 -m venv .venv
   source .venv/bin/activate
   pip install --upgrade pip
   pip install -r backend/requirements.txt
   ```
3. Run database migrations and start the FastAPI backend:
   ```bash
   cd backend
   alembic upgrade head
   uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
   ```
4. In a second terminal, install frontend packages and start Vite:
   ```bash
   cd frontend
   npm ci
   npm run dev
   ```
5. Open http://127.0.0.1:5173.

---

## Option 3: Linux (Ubuntu / Debian)

1. Install system dependencies:
   ```bash
   sudo apt-get update
   sudo apt-get install -y python3.12 python3.12-venv nodejs npm libimage-exiftool-perl ffmpeg
   ```
   *(If `nodejs` 22 is not in your distro repo, install Node 22 via NodeSource or `nvm`.)*
2. Set up the backend:
   ```bash
   git clone https://github.com/shareefmx/ProvLog.git
   cd ProvLog
   python3.12 -m venv .venv
   source .venv/bin/activate
   pip install --upgrade pip
   pip install -r backend/requirements.txt
   cd backend
   alembic upgrade head
   uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
3. Install and start the frontend:
   ```bash
   cd frontend
   npm ci
   npm run dev
   ```

---

## Option 4: Windows 11 (Native PowerShell or WSL2)

**WSL2 (Ubuntu)** follows the exact Linux steps above and is recommended for FFmpeg/ExifTool compatibility.

**Native PowerShell:**
1. Install Python 3.12, Node.js 22 LTS, FFmpeg, and ExifTool (for example via `winget`):
   ```powershell
   winget install Python.Python.3.12
   winget install OpenJS.NodeJS.LTS
   winget install Gyan.FFmpeg
   winget install OliverBetz.ExifTool
   ```
   Ensure `exiftool.exe`, `ffmpeg.exe`, and `ffprobe.exe` are on your `PATH`, or configure `PROVLOG_EXIFTOOL_BIN`, `PROVLOG_FFMPEG_BIN`, and `PROVLOG_FFPROBE_BIN`.
2. Backend setup:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r backend\requirements.txt
   cd backend
   alembic upgrade head
   uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
3. Frontend setup:
   ```powershell
   cd frontend
   npm ci
   npm run dev
   ```

---

## Environment Configuration (`PROVLOG_*`)

All backend settings use the `PROVLOG_` prefix (`backend/app/core/config.py`):

| Variable | Default | Description |
|---|---|---|
| `PROVLOG_HOST` | `127.0.0.1` | Bind host (`localhost` only by default) |
| `PROVLOG_PORT` | `8000` | Backend HTTP port |
| `PROVLOG_DATA_DIR` | `./backend/data` | Storage root for SQLite DB, `uploads/`, `outputs/`, `frames/` |
| `PROVLOG_DATABASE_URL` | `sqlite:///<data_dir>/provlog.db` | SQLAlchemy database URL |
| `PROVLOG_MAX_IMAGE_SIZE_BYTES` | `26214400` (25 MB) | Max uploaded image size |
| `PROVLOG_MAX_VIDEO_SIZE_BYTES` | `524288000` (500 MB) | Max uploaded video size |
| `PROVLOG_RETENTION_HOURS` | `24` | Auto-expiry window for stored upload/output/frame artifacts |
| `PROVLOG_SUBPROCESS_TIMEOUT_SECONDS` | `30` | Timeout per ExifTool / FFmpeg / FFprobe invocation |
| `PROVLOG_EXIFTOOL_BIN` | `exiftool` | ExifTool binary path or name |
| `PROVLOG_FFPROBE_BIN` | `ffprobe` | FFprobe binary path or name |
| `PROVLOG_FFMPEG_BIN` | `ffmpeg` | FFmpeg binary path or name |
