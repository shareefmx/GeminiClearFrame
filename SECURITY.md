# MediaLens Security Architecture & Threat Controls

All uploaded files and extracted metadata values are treated as **untrusted input**.

---

## Implemented Controls

1. **Magic-Byte File Validation (`backend/app/services/validate.py`):**
   - Inspects file headers rather than trusting file extensions or `Content-Type` headers.
   - Supported signatures: JPEG, PNG, WebP (`RIFF...WEBP`), TIFF (`II*\0`/`MM\0*`), BMP (`BM`), HEIC (`ftypheic`/`ftypheix`/`ftypmif1`/`ftypmsf1`), MP4 (`ftypisom`/`ftypmp42`/`ftypavc1`/`ftypiso...`), MOV (`ftypqt  `), MKV/WEBM (EBML `\x1a\x45\xdf\xa3` + `DocType`), AVI (`RIFF...AVI `).
2. **Strict File Size Caps:**
   - Images capped at **25 MB** (`PROVLOG_MAX_IMAGE_SIZE_BYTES`, configurable).
   - Videos capped at **500 MB** (`PROVLOG_MAX_VIDEO_SIZE_BYTES`, configurable).
   - Uploads are streamed in bounded chunks and aborted immediately if the cap is exceeded.
3. **Decompression Bomb Protection:**
   - `PIL.Image.MAX_IMAGE_PIXELS = 89_478_485` is enforced whenever opening images in Pillow to prevent memory exhaustion on crafted PNG/TIFF payloads.
4. **Path Traversal & Filesystem Isolation (`backend/app/services/storage.py`):**
   - Files are stored under server-generated UUIDs (`storage_key`), never user-supplied filenames.
   - Path resolution verifies `.resolve()` remains inside `uploads_dir`, `outputs_dir`, or `frames_dir`.
   - API responses never expose arbitrary host filesystem paths (`outputs.path` is an opaque storage filename/key, served via `GET /api/jobs/{id}/download` with `X-Content-Type-Options: nosniff`).
5. **Safe Subprocess Execution (`shell=False`):**
   - ExifTool, FFprobe, and FFmpeg are always invoked with explicit argument arrays — never `shell=True` or shell string interpolation.
   - Tag keys passed to ExifTool in `services/cleanup.py` come strictly from static Python allowlist sets (`ALLOWED_TAGS`).
   - All subprocess calls enforce `subprocess_timeout_seconds` (default 30s).
6. **Frontend Escaping & Safe Rendering:**
   - React JSX automatically escapes extracted metadata strings; `dangerouslySetInnerHTML` is never used on metadata, filenames, or logs.
7. **Network Exposure:**
   - Backend binds to `127.0.0.1` by default.
   - CORS allows explicit localhost development/Compose origins only, with `allow_credentials=False`.

---

## Automated Security Scanning

CI executes on every push and pull request (`.github/workflows/ci.yml`):
- **`bandit -r backend/app -ll -q`** for Python static security analysis.
- **`pip-audit -r backend/requirements.txt`** for Python dependency CVEs (currently ignoring `CVE-2026-137940` in `pillow 13.0.0`, which has no patched upstream version yet).
- **`npm audit --omit=dev --audit-level=high`** for frontend production dependencies.

---

## Known Limitations

- MediaLens ships without built-in authentication or TLS termination. Always keep it bound to `localhost` or place it behind an authenticated HTTPS reverse proxy if accessed remotely.
- Synthetic/untrusted EXIF or FFmpeg containers rely on upstream C/Perl parser memory safety; keep OS `libimage-exiftool-perl` and `ffmpeg` packages patched regularly.
