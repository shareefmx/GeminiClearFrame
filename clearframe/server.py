from __future__ import annotations

import asyncio
import hashlib
import json
import re
import shutil
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import urlparse

from fastapi import (
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError, model_validator

from clearframe import __app_name__, __author__, __homepage__, __version__
from clearframe.config import (
    MAX_IMAGE_BYTES,
    MAX_VIDEO_BYTES,
    AppPaths,
    load_settings,
    save_settings,
)
from clearframe.engines import (
    EngineError,
    apply_custom_metadata,
    ensure_all_engines,
    get_engines_status,
    read_media_metadata,
)
from clearframe.jobs import JobManager
from clearframe.media_editor import (
    CLARITY_PRESETS,
    get_media_tools_status,
    probe_media,
    resolve_output_ext,
)

_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_REGION_RE = re.compile(r"^(?:\d+,\d+,\d+,\d+|br:auto|br:(?:\d+,\d+|auto),\d+,\d+)$")

_MIME_MAP = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".mkv": "video/x-matroska",
}


class MetadataFields(BaseModel):
    title: str = Field(default="", max_length=200)
    author: str = Field(default="", max_length=200)
    copyright: str = Field(default="", max_length=200)
    comment: str = Field(default="", max_length=400)


class EditOptions(BaseModel):
    resolution: Literal["original", "480p", "720p", "1080p", "2160p", "1k", "2k", "4k"] = "original"
    clarity_preset: Literal["off", "natural", "crisp", "ultra", "vivid", "custom"] = "off"
    clarity: float = Field(default=0.0, ge=0.0, le=2.0)
    sharpness: float = Field(default=1.0, ge=0.5, le=2.5)
    contrast: float = Field(default=1.0, ge=0.5, le=2.0)
    brightness: float = Field(default=1.0, ge=0.5, le=2.0)
    saturation: float = Field(default=1.0, ge=0.0, le=2.0)
    denoise: Literal["off", "light", "medium"] = "off"
    auto_tone: bool = False
    aspect_ratio: Literal["original", "16:9", "9:16", "1:1", "4:5", "4:3", "3:2"] = "original"
    rotate: Literal[0, 90, 180, 270] = 0
    flip_h: bool = False
    flip_v: bool = False
    trim_start: float | None = Field(default=None, ge=0.0)
    trim_end: float | None = Field(default=None, gt=0.0)
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    output_format: Literal["original", "jpg", "jpeg", "png", "webp", "bmp", "mp4", "mov", "mkv"] = (
        "original"
    )

    @model_validator(mode="after")
    def _validate_trim_range(self) -> EditOptions:
        if (
            self.trim_start is not None
            and self.trim_end is not None
            and self.trim_end <= self.trim_start
        ):
            raise ValueError("trim_end must be greater than trim_start.")
        return self


class EnhanceJobRequest(BaseModel):
    edit: EditOptions = Field(default_factory=EditOptions)
    metadata: MetadataFields = Field(default_factory=MetadataFields)
    use_source: Literal["output", "input"] = "output"


class ImageJobOptions(BaseModel):
    mode: Literal["watermark", "edit", "watermark_and_edit"] = "watermark"
    denoise: Literal["ai", "ns", "telea", "soft", "off"] = "off"
    sigma: float = Field(default=50.0, ge=1.0, le=150.0)
    strength: float = Field(default=120.0, ge=0.0, le=300.0)
    threshold: float = Field(default=0.25, ge=0.0, le=1.0)
    force: bool = False
    legacy: bool = False
    edit: EditOptions = Field(default_factory=EditOptions)
    metadata: MetadataFields = Field(default_factory=MetadataFields)


class VideoJobOptions(BaseModel):
    mode: Literal["watermark", "edit", "watermark_and_edit"] = "watermark"
    mark: Literal["auto", "diamond", "veo"] = "auto"
    legacy: bool = False
    ml: bool = False
    cpu: bool = False
    denoise: Literal["ai", "ns", "telea", "soft", "off"] | None = None
    sigma: float = Field(default=50.0, ge=1.0, le=150.0)
    strength: float | None = Field(default=None, ge=0.0, le=300.0)
    threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    variant: Literal["auto", "720p-1", "720p-2"] = "auto"
    region: str = ""
    fallback_region: str = ""
    snap: bool = False
    snap_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    force: bool = False
    auto_fallback: bool = True
    veo_alpha: float | None = Field(default=None, ge=0.05, le=3.0)
    edit: EditOptions = Field(default_factory=EditOptions)
    metadata: MetadataFields = Field(default_factory=MetadataFields)

    @model_validator(mode="after")
    def _validate_regions(self) -> VideoJobOptions:
        for field_name in ("region", "fallback_region"):
            val = str(getattr(self, field_name) or "").strip()
            setattr(self, field_name, val)
            if val and not _REGION_RE.match(val):
                raise ValueError(
                    f"{field_name} must match 'x,y,w,h', 'br:auto', "
                    "'br:mx,my,w,h', or 'br:auto,w,h'."
                )
        return self


def sanitize_filename(raw: str | None) -> str:
    base = Path(raw or "upload").name
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    if not cleaned:
        cleaned = "media_file"
    return cleaned[:120]


def detect_media_magic(header: bytes) -> tuple[str, str] | None:
    """Detect real media type from file header bytes -> (media_type, ext)."""
    if header.startswith(b"\xff\xd8\xff"):
        return ("image", ".jpg")
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return ("image", ".png")
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return ("image", ".webp")
    if header.startswith(b"BM"):
        return ("image", ".bmp")
    if len(header) >= 12 and header[4:8] == b"ftyp":
        brand = header[8:12]
        if brand == b"qt  ":
            return ("video", ".mov")
        return ("video", ".mp4")
    if header.startswith(b"\x1a\x45\xdf\xa3"):
        if b"matroska" in header[:64].lower():
            return ("video", ".mkv")
        return ("video", ".mkv")
    return None


def _extract_host(raw_host: str | None) -> str:
    if not raw_host:
        return ""
    raw = raw_host.strip().lower()
    if raw.startswith("["):
        end = raw.find("]")
        return raw[1:end] if end != -1 else raw
    return raw.split(":", 1)[0]


def _is_local_url(raw_url: str | None) -> bool:
    if not raw_url:
        return True
    parsed = urlparse(raw_url)
    host = (parsed.hostname or "").lower()
    return host in _LOCAL_HOSTS


def create_app(paths: AppPaths | None = None) -> FastAPI:
    resolved_paths = paths or AppPaths.resolve()
    web_dir = Path(__file__).resolve().parent / "web"

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        manager = JobManager(resolved_paths)
        app.state.paths = resolved_paths
        app.state.manager = manager
        try:
            yield
        finally:
            manager.shutdown()

    app = FastAPI(title=__app_name__, version=__version__, lifespan=lifespan)

    @app.middleware("http")
    async def local_only_guard(request: Request, call_next: Any) -> Response:
        host = _extract_host(request.headers.get("host"))
        if host not in _LOCAL_HOSTS:
            return JSONResponse(
                status_code=403,
                content={"error": "Forbidden host", "detail": "Local connections only."},
            )
        origin = request.headers.get("origin")
        if origin and not _is_local_url(origin):
            return JSONResponse(
                status_code=403,
                content={"error": "Forbidden origin", "detail": "Remote browser origins rejected."},
            )
        if request.method in {"POST", "PUT", "DELETE", "PATCH"}:
            referer = request.headers.get("referer")
            if referer and not _is_local_url(referer):
                return JSONResponse(
                    status_code=403,
                    content={"error": "Forbidden referer", "detail": "Remote referers rejected."},
                )
        return await call_next(request)

    def _manager(req: Request) -> JobManager:
        return req.app.state.manager

    def _paths(req: Request) -> AppPaths:
        return req.app.state.paths

    @app.get("/api/health")
    def health(request: Request) -> dict[str, Any]:
        p = _paths(request)
        m = _manager(request)
        engines = get_engines_status(p)
        jobs_summary = m.list_jobs(page=1, page_size=1)
        return {
            "status": "ok",
            "app": __app_name__,
            "version": __version__,
            "author": __author__,
            "homepage": __homepage__,
            "data_dir": str(p.data_dir),
            "engines": engines,
            "media_tools": get_media_tools_status(),
            "stats": jobs_summary["stats"],
        }

    @app.get("/api/settings")
    def get_settings_route(request: Request) -> dict[str, Any]:
        p = _paths(request)
        return {
            "settings": load_settings(p),
            "data_dir": str(p.data_dir),
            "jobs_dir": str(p.jobs_dir),
            "engines": get_engines_status(p),
            "media_tools": get_media_tools_status(),
            "clarity_presets": CLARITY_PRESETS,
        }

    @app.post("/api/settings")
    def update_settings_route(payload: dict[str, Any], request: Request) -> dict[str, Any]:
        p = _paths(request)
        for section, model_cls in (
            ("image", ImageJobOptions),
            ("video", VideoJobOptions),
            ("edit", EditOptions),
        ):
            if section in payload:
                if not isinstance(payload[section], dict):
                    raise HTTPException(
                        status_code=400, detail=f"'{section}' settings must be a JSON object."
                    )
                try:
                    payload[section] = model_cls(**payload[section]).model_dump()
                except ValidationError as exc:
                    raise HTTPException(status_code=400, detail=json.loads(exc.json())) from exc
        updated = save_settings(payload, p)
        return {"settings": updated}

    @app.post("/api/engines/reinstall")
    def reinstall_engines_route(request: Request) -> dict[str, Any]:
        p = _paths(request)
        try:
            ensure_all_engines(p, force=True)
        except EngineError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        return {"engines": get_engines_status(p)}

    @app.post("/api/jobs", status_code=202)
    async def create_job_route(
        request: Request,
        file: Annotated[UploadFile, File(...)],
        options: Annotated[str, Form()] = "{}",
    ) -> dict[str, Any]:
        p = _paths(request)
        m = _manager(request)

        try:
            raw_opts = json.loads(options or "{}")
            if not isinstance(raw_opts, dict):
                raise ValueError("options must be a JSON object")
        except (ValueError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=400, detail=f"Invalid options JSON: {exc}") from exc

        safe_name = sanitize_filename(file.filename)
        job_id = str(uuid.uuid4())
        job_dir = p.jobs_dir / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        temp_path = job_dir / "upload.tmp"

        total_size = 0
        sha = hashlib.sha256()
        header_buf = bytearray()
        detected: tuple[str, str] | None = None

        try:
            with temp_path.open("wb") as out_fh:
                while True:
                    chunk = await file.read(1024 * 1024)
                    if not chunk:
                        break
                    if detected is None and len(header_buf) < 128:
                        need = 128 - len(header_buf)
                        header_buf.extend(chunk[:need])
                        detected = detect_media_magic(bytes(header_buf))
                        # Only reject before receiving at least 12 header bytes if unambiguous
                        if detected is None and len(header_buf) >= 12:
                            raise HTTPException(
                                status_code=400,
                                detail=(
                                    "Unsupported file format. Supported: JPG, PNG, WebP, "
                                    "BMP images and MP4, MOV, MKV videos."
                                ),
                            )
                    total_size += len(chunk)
                    limit = (
                        MAX_IMAGE_BYTES if detected and detected[0] == "image" else MAX_VIDEO_BYTES
                    )
                    if total_size > limit:
                        limit_mb = limit // (1024 * 1024)
                        kind = detected[0] if detected else "media"
                        raise HTTPException(
                            status_code=413,
                            detail=f"File exceeds {limit_mb} MB limit for {kind} files.",
                        )
                    sha.update(chunk)
                    out_fh.write(chunk)

            if total_size == 0:
                raise HTTPException(status_code=400, detail="Uploaded file is empty.")
            if detected is None:
                detected = detect_media_magic(bytes(header_buf))
            if detected is None:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "Unsupported file format. Supported: JPG, PNG, WebP, "
                        "BMP images and MP4, MOV, MKV videos."
                    ),
                )
            if detected[0] == "image" and total_size > MAX_IMAGE_BYTES:
                limit_mb = MAX_IMAGE_BYTES // (1024 * 1024)
                raise HTTPException(
                    status_code=413,
                    detail=f"File exceeds {limit_mb} MB limit for image files.",
                )

            media_type, canonical_ext = detected
            if media_type == "image":
                try:
                    validated_opts = ImageJobOptions(**raw_opts).model_dump()
                except ValidationError as exc:
                    raise HTTPException(status_code=400, detail=str(exc)) from exc
            else:
                try:
                    validated_opts = VideoJobOptions(**raw_opts).model_dump()
                except ValidationError as exc:
                    raise HTTPException(status_code=400, detail=str(exc)) from exc

            try:
                resolve_output_ext(
                    media_type,
                    canonical_ext,
                    validated_opts.get("edit", {}).get("output_format"),
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

            final_input = job_dir / f"input{canonical_ext}"
            temp_path.replace(final_input)
        except HTTPException:
            shutil.rmtree(job_dir, ignore_errors=True)
            raise
        except Exception as exc:
            shutil.rmtree(job_dir, ignore_errors=True)
            raise HTTPException(status_code=500, detail=f"Upload failed: {exc}") from exc

        return m.create_job(
            job_id=job_id,
            filename=safe_name,
            media_type=media_type,
            ext=canonical_ext,
            size_bytes=total_size,
            sha256=sha.hexdigest(),
            options=validated_opts,
            input_path=final_input,
        )

    @app.get("/api/jobs")
    def list_jobs_route(
        request: Request,
        search: str = Query(default="", max_length=120),
        status: str = Query(default="", max_length=32),
        media_type: str = Query(default="", max_length=16),
        sort_by: Literal["created_at", "filename", "size_bytes", "status"] = "created_at",
        sort_dir: Literal["asc", "desc"] = "desc",
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=100),
    ) -> dict[str, Any]:
        return _manager(request).list_jobs(
            search=search,
            status=status,
            media_type=media_type,
            sort_by=sort_by,
            sort_dir=sort_dir,
            page=page,
            page_size=page_size,
        )

    @app.get("/api/jobs/{job_id}")
    def get_job_route(job_id: str, request: Request) -> dict[str, Any]:
        job = _manager(request).get_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        return job

    @app.get("/api/jobs/{job_id}/events")
    async def job_events_route(
        job_id: str,
        request: Request,
        since_seq: int = Query(default=0, ge=0),
        last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    ) -> StreamingResponse:
        m = _manager(request)
        if m.get_job(job_id, include_events=False) is None:
            raise HTTPException(status_code=404, detail="Job not found.")

        cursor = since_seq
        if last_event_id and last_event_id.isdigit():
            cursor = max(cursor, int(last_event_id))

        async def event_stream() -> AsyncGenerator[str, None]:
            nonlocal cursor
            idle_ticks = 0
            while True:
                if await request.is_disconnected():
                    break
                job = m.get_job(job_id, include_events=False)
                if job is None:
                    break
                events = m.list_events(job_id, cursor)
                for ev in events:
                    cursor = ev["seq"]
                    yield f"id: {ev['seq']}\nevent: job_event\ndata: {json.dumps(ev)}\n\n"
                    idle_ticks = 0
                if job["status"] in {"completed", "skipped", "failed"} and not events:
                    done_data = json.dumps({"status": job["status"], "seq": cursor})
                    yield f"event: done\ndata: {done_data}\n\n"
                    break
                await asyncio.to_thread(m.wait_for_events, job_id, cursor, 0.25)
                idle_ticks += 1
                if idle_ticks % 20 == 0:
                    yield ": keepalive\n\n"

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @app.get("/api/jobs/{job_id}/input")
    def job_input_route(job_id: str, request: Request) -> FileResponse:
        paths_info = _manager(request).get_job_paths(job_id)
        if paths_info is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        _, in_path, _, _ = paths_info
        if not in_path.is_file():
            raise HTTPException(status_code=404, detail="Original input file not found.")
        media_mime = _MIME_MAP.get(in_path.suffix.lower(), "application/octet-stream")
        return FileResponse(
            path=in_path,
            media_type=media_mime,
            headers={"X-Content-Type-Options": "nosniff"},
        )

    @app.get("/api/jobs/{job_id}/output")
    def job_output_route(
        job_id: str,
        request: Request,
        download: bool = Query(default=False),
    ) -> FileResponse:
        paths_info = _manager(request).get_job_paths(job_id)
        if paths_info is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        filename, _, out_path, _ = paths_info
        if out_path is None or not out_path.is_file():
            raise HTTPException(status_code=404, detail="Processed output is not available.")
        media_mime = _MIME_MAP.get(out_path.suffix.lower(), "application/octet-stream")
        stem = Path(filename).stem
        out_name = f"geminiclearframe_{stem}{out_path.suffix}"
        if download:
            return FileResponse(
                path=out_path,
                media_type=media_mime,
                filename=out_name,
                headers={"X-Content-Type-Options": "nosniff"},
            )
        return FileResponse(
            path=out_path,
            media_type=media_mime,
            headers={"X-Content-Type-Options": "nosniff"},
        )

    @app.get("/api/jobs/{job_id}/metadata")
    def job_metadata_route(job_id: str, request: Request) -> dict[str, Any]:
        paths_info = _manager(request).get_job_paths(job_id)
        if paths_info is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        _, in_path, out_path, _ = paths_info
        return {
            "exiftool_available": shutil.which("exiftool") is not None,
            "input_metadata": read_media_metadata(in_path),
            "output_metadata": read_media_metadata(out_path) if out_path else {},
        }

    @app.post("/api/jobs/{job_id}/metadata")
    def update_job_metadata_route(
        job_id: str,
        payload: MetadataFields,
        request: Request,
    ) -> dict[str, Any]:
        m = _manager(request)
        paths_info = m.get_job_paths(job_id)
        if paths_info is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        _, _, out_path, media_type = paths_info
        if out_path is None or not out_path.is_file():
            raise HTTPException(
                status_code=409,
                detail="Processed output must exist before editing output metadata.",
            )
        try:
            changed = apply_custom_metadata(out_path, media_type, payload.model_dump())
        except EngineError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if changed:
            m.append_event(job_id, "info", "Updated user metadata fields on output copy.", None)
        return {
            "updated": changed,
            "output_metadata": read_media_metadata(out_path),
        }

    @app.get("/api/jobs/{job_id}/info")
    def job_info_route(job_id: str, request: Request) -> dict[str, Any]:
        paths_info = _manager(request).get_job_paths(job_id)
        if paths_info is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        _, in_path, out_path, media_type = paths_info
        return {
            "media_type": media_type,
            "input": probe_media(in_path, media_type),
            "output": probe_media(out_path, media_type) if out_path else {},
        }

    @app.post("/api/jobs/{job_id}/enhance", status_code=202)
    def enhance_existing_job_route(
        job_id: str,
        payload: EnhanceJobRequest,
        request: Request,
    ) -> dict[str, Any]:
        p = _paths(request)
        m = _manager(request)
        paths_info = m.get_job_paths(job_id)
        if paths_info is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        filename, in_path, out_path, media_type = paths_info
        source_path = (
            out_path
            if payload.use_source == "output" and out_path is not None and out_path.is_file()
            else in_path
        )
        if not source_path.is_file():
            raise HTTPException(status_code=404, detail="Source media file not found.")

        src_ext = source_path.suffix.lower()
        try:
            resolve_output_ext(media_type, src_ext, payload.edit.output_format)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        new_id = str(uuid.uuid4())
        new_dir = p.jobs_dir / new_id
        new_dir.mkdir(parents=True, exist_ok=True)
        dest_input = new_dir / f"input{src_ext}"
        try:
            shutil.copy2(source_path, dest_input)
            digest = hashlib.sha256()
            with dest_input.open("rb") as fh:
                for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                    digest.update(chunk)
            size_bytes = dest_input.stat().st_size
        except Exception as exc:
            shutil.rmtree(new_dir, ignore_errors=True)
            raise HTTPException(status_code=500, detail=f"Failed to stage media: {exc}") from exc

        stem = Path(filename).stem
        res_tag = payload.edit.resolution
        label_suffix = f"_{res_tag}" if res_tag != "original" else "_edited"
        new_filename = sanitize_filename(f"{stem}{label_suffix}{src_ext}")
        return m.create_job(
            job_id=new_id,
            filename=new_filename,
            media_type=media_type,
            ext=src_ext,
            size_bytes=size_bytes,
            sha256=digest.hexdigest(),
            options={
                "mode": "edit",
                "edit": payload.edit.model_dump(),
                "metadata": payload.metadata.model_dump(),
            },
            input_path=dest_input,
        )

    @app.post("/api/jobs/{job_id}/retry")
    def retry_job_route(job_id: str, request: Request) -> dict[str, Any]:
        job = _manager(request).retry_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        return job

    @app.delete("/api/jobs/{job_id}")
    def delete_job_route(job_id: str, request: Request) -> dict[str, Any]:
        deleted = _manager(request).delete_job(job_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Job not found.")
        return {"deleted": True, "id": job_id}

    if web_dir.is_dir():
        app.mount("/static", StaticFiles(directory=str(web_dir)), name="static")

        @app.get("/", include_in_schema=False)
        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str = "") -> FileResponse:
            if full_path == "api" or full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API endpoint not found.")
            candidate = (web_dir / full_path).resolve()
            if full_path and candidate.is_relative_to(web_dir.resolve()) and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(web_dir / "index.html")

    return app
