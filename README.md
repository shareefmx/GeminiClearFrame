# ProvLog

Inspect images and videos for AI markers (C2PA, IPTC, XMP, and visible Gemini
and Veo watermarks), review the evidence behind each verdict, and remove GPS
and device details while keeping AI provenance intact.

## Phase 1 setup

Phase 1 includes the application shell and API health check. The media analysis
and upload workflow will be added in later phases.

### Requirements

- Python 3.10 or newer
- Node.js 22.12 or newer and npm

### Start the API

From the repository root, create and activate a virtual environment, then
install the backend requirements:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
```

On Windows, activate the environment with
`.venv\Scripts\activate` instead.

Start the API:

```bash
uvicorn app.main:app --reload --app-dir backend --port 8000
```

The health endpoint is available at <http://localhost:8000/health> and returns
`{"status":"ok"}` when the API is running.

### Start the frontend

In a second terminal, install dependencies and start the development server:

```bash
cd frontend
npm install
npm run dev
```

Open the URL printed by Vite (by default <http://localhost:5173>). The app
shell checks the API through the development server proxy, so start the API
first to see its online status.
