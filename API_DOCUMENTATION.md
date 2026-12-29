# MediaLens API Documentation

All backend endpoints are mounted under the `/api` prefix. Interactive OpenAPI documentation is available locally at `http://127.0.0.1:8000/docs` when running the backend.

Errors follow a consistent JSON schema (`AppError`):

```json
{
  "code": "INVALID_FILE",
  "message": "Unsupported file format",
  "hint": "Upload a supported image or video."
}
```

---

## Endpoints

### 1. Health & Engine Status
- **`GET /api/health`**
  - Returns overall service status (`"ok"` or `"degraded"`), version, dependency readiness (`c2pa`, `exiftool`, `ffprobe`, `ffmpeg`, `image_adapter`, `video_adapter`, `gpu`), and local storage usage bytes/limits.

### 2. Inspection & Batches
- **`POST /api/inspect`** (`multipart/form-data`)
  - Fields: `file` (required binary upload), `operation` (optional string, default `"inspect"`).
  - Returns `202 Accepted`: `{ "jobId": "<uuid>" }`.
- **`POST /api/batches`** (`multipart/form-data`)
  - Fields: `files` (one or more media uploads), `name` (optional string, default `"Media Batch"`).
  - Returns `202 Accepted`: `BatchSummarySchema` (`id`, `name`, `status`, `total_files`, `completed_files`, `failed_files`, `jobs[]`).
- **`GET /api/batches`** — Lists the 25 most recent batches.
- **`GET /api/batches/{batch_id}`** — Returns `BatchSummarySchema` with child job statuses.
- **`POST /api/batches/{batch_id}/pause`** — Pauses queued child jobs in SQLite.
- **`POST /api/batches/{batch_id}/resume`** — Resumes queued child jobs onto background workers.
- **`POST /api/batches/{batch_id}/cancel`** — Cancels active/queued jobs and logs a `cancelled` event.
- **`POST /api/batches/{batch_id}/retry`** — Re-queues failed or cancelled jobs that retain stored media.

### 3. Jobs, Media, Frames & Reports
- **`GET /api/jobs/{job_id}`**
  - Returns full `JobDetailResponse`: file info, `sha256`, `status`, `verdict`, `duration_ms`, `explanation`, `evidence[]`, `c2pa`, `watermark`, `technical`, `metadata`, `frames[]`, `events[]`, `has_output`, `output_filename`.
- **`GET /api/jobs/{job_id}/events`** (`text/event-stream`)
  - Streams SSE `job_event` records `{seq, time, level, step, message, progress}` and terminal `done` event. Supports `since_seq` query parameter and `Last-Event-ID` header for replay/reconnect.
- **`GET /api/jobs/{job_id}/media`** — Streams the stored original upload (`X-Content-Type-Options: nosniff`).
- **`GET /api/jobs/{job_id}/frames/{frame_name}`** — Streams an extracted PNG timeline frame (`X-Content-Type-Options: nosniff`).
- **`GET /api/jobs/{job_id}/report?format=json|csv`**
  - Exports a downloadable MediaLens JSON (`schema_version: "1.1"`) or CSV report including `limitations_notice`.
- **`DELETE /api/jobs/{job_id}?delete_files=true|false`**
  - Deletes the DB job record (cascading evidence/events/outputs). When `delete_files=false`, preserves original/output media files on disk (`files_deleted: false`).

### 4. Privacy Cleanup
- **`GET /api/jobs/{job_id}/privacy-preview`**
  - Returns `PrivacyPreviewResponseSchema`: `c2pa_protected`, `eligible_fields[]` grouped by category (`gps`, `serial`, `owner`, `comments`), and `protected_fields[]`.
- **`POST /api/jobs/{job_id}/clean`**
  - Body: `{ "remove": ["gps", "serial", "owner", "comments"] }`.
  - Returns `409 Conflict` (`C2PA_PROTECTED`) if the file carries a C2PA manifest.
  - Copies original -> strips allowlisted tags -> verifies zero AI provenance drift -> returns `CleanResponse` with `diff[]`, `before_sha256`, `after_sha256`, `ai_evidence_verified: true`.
- **`GET /api/jobs/{job_id}/download`**
  - Downloads the verified cleaned copy (`cleaned_<filename>`).

### 5. History, Dashboard & Global Logs
- **`GET /api/history`**
  - Query params: `search`, `verdict`, `date_from`, `date_to`, `sort_by` (`created_at|filename|size|verdict`), `sort_dir` (`asc|desc`), `page`, `page_size`.
  - Returns paginated `items[]`, aggregate `stats` (total files, images, videos, verdicts, watermarks, C2PA, cleanups), `file_types[]`, `daily_activity[]`, and `recent_activity[]`.
- **`GET /api/dashboard/stats`** — Returns overview statistics, chart aggregates, and recent activity.
- **`GET /api/logs`**
  - Query params: `severity` (`info|success|warning|error`), `search`, `job_id`, `date_from`, `date_to`, `limit`.
- **`GET /api/logs/stream`** (`text/event-stream`)
  - Streams live backend events across all active jobs (`since_id`, `Last-Event-ID`).
