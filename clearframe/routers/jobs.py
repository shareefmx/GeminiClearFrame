from __future__ import annotations

import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import sys
import uuid
import zipfile
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import (
    APIRouter,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import ValidationError

from clearframe.media_editor import probe_media, resolve_output_ext
from clearframe.routers.common import (
    MIME_MAP,
    check_c2pa_before_mutation,
    get_manager,
    get_paths,
    sanitize_filename,
    stream_upload_to_path,
)
from clearframe.schemas import EnhanceJobRequest, ExportRequest, ImageJobOptions, VideoJobOptions

router = APIRouter(prefix="/api", tags=["jobs"])


@router.post("/jobs", status_code=202)
async def create_job_route(
    request: Request,
    file: Annotated[UploadFile, File(...)],
    options: Annotated[str, Form()] = "{}",
) -> dict[str, Any]:
    p = get_paths(request)
    m = get_manager(request)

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

    try:
        media_type, canonical_ext, total_size, sha_hex = await stream_upload_to_path(
            file, temp_path
        )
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
        check_c2pa_before_mutation(final_input, media_type, validated_opts)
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
        sha256=sha_hex,
        options=validated_opts,
        input_path=final_input,
    )


@router.get("/jobs")
@router.get("/history")
@router.get("/history/search")
def list_jobs_route(
    request: Request,
    search: str = Query(default="", max_length=120),
    status: str = Query(default="", max_length=32),
    media_type: str = Query(default="", max_length=16),
    batch_id: str = Query(default="", max_length=64),
    sort_by: Literal["created_at", "filename", "size_bytes", "status", "duration_ms"] = (
        "created_at"
    ),
    sort_dir: Literal["asc", "desc"] = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    return get_manager(request).list_jobs(
        search=search,
        status=status,
        media_type=media_type,
        batch_id=batch_id,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )


@router.get("/jobs/{job_id}")
def get_job_route(job_id: str, request: Request) -> dict[str, Any]:
    job = get_manager(request).get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    return job


@router.post("/jobs/{job_id}/cancel")
def cancel_job_route(job_id: str, request: Request) -> dict[str, Any]:
    job = get_manager(request).cancel_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    return job


@router.get("/jobs/{job_id}/events")
async def job_events_route(
    job_id: str,
    request: Request,
    since_seq: int = Query(default=0, ge=0),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
) -> StreamingResponse:
    m = get_manager(request)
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
            if job["status"] in {"completed", "skipped", "failed", "cancelled"} and not events:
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


@router.get("/jobs/{job_id}/input")
def job_input_route(job_id: str, request: Request) -> FileResponse:
    paths_info = get_manager(request).get_job_paths(job_id)
    if paths_info is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    _, in_path, _, _ = paths_info
    if not in_path.is_file():
        raise HTTPException(status_code=404, detail="Original input file not found.")
    media_mime = MIME_MAP.get(in_path.suffix.lower(), "application/octet-stream")
    return FileResponse(
        path=in_path,
        media_type=media_mime,
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.get("/jobs/{job_id}/output")
def job_output_route(
    job_id: str,
    request: Request,
    download: bool = Query(default=False),
) -> FileResponse:
    paths_info = get_manager(request).get_job_paths(job_id)
    if paths_info is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    filename, _, out_path, _ = paths_info
    if out_path is None or not out_path.is_file():
        raise HTTPException(status_code=404, detail="Processed output is not available.")
    media_mime = MIME_MAP.get(out_path.suffix.lower(), "application/octet-stream")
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


@router.get("/jobs/{job_id}/info")
def job_info_route(job_id: str, request: Request) -> dict[str, Any]:
    paths_info = get_manager(request).get_job_paths(job_id)
    if paths_info is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    _, in_path, out_path, media_type = paths_info
    return {
        "media_type": media_type,
        "input": probe_media(in_path, media_type),
        "output": probe_media(out_path, media_type) if out_path else {},
    }


@router.post("/jobs/{job_id}/enhance", status_code=202)
def enhance_existing_job_route(
    job_id: str,
    payload: EnhanceJobRequest,
    request: Request,
) -> dict[str, Any]:
    p = get_paths(request)
    m = get_manager(request)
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

    check_c2pa_before_mutation(
        source_path,
        media_type,
        {"confirm_c2pa_invalidation": payload.confirm_c2pa_invalidation},
    )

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
            "privacy": payload.privacy.model_dump(),
            "confirm_c2pa_invalidation": payload.confirm_c2pa_invalidation,
        },
        input_path=dest_input,
    )


@router.post("/jobs/{job_id}/reveal")
def reveal_output_route(job_id: str, request: Request) -> dict[str, Any]:
    paths_info = get_manager(request).get_job_paths(job_id)
    if paths_info is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    _, in_path, out_path, _ = paths_info
    target = out_path if out_path and out_path.is_file() else in_path
    if not target.is_file():
        raise HTTPException(status_code=404, detail="File not found on disk.")
    if os.environ.get("GEMINICLEARFRAME_DISABLE_FILE_MANAGER") == "1":
        return {"revealed": False, "reason": "Disabled by environment."}

    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(target)], shell=False)  # noqa: S603, S607
        elif os.name == "nt":
            subprocess.Popen(["explorer", f"/select,{target}"], shell=False)  # noqa: S603, S607
        elif shutil.which("xdg-open"):
            subprocess.Popen(["xdg-open", str(target.parent)], shell=False)  # noqa: S603, S607
        else:
            return {"revealed": False, "reason": "No desktop file manager found."}
        return {"revealed": True}
    except OSError as exc:
        return {"revealed": False, "reason": str(exc)}


@router.post("/jobs/{job_id}/retry")
def retry_job_route(job_id: str, request: Request) -> dict[str, Any]:
    job = get_manager(request).retry_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    return job


@router.delete("/jobs/{job_id}")
def delete_job_route(job_id: str, request: Request) -> dict[str, Any]:
    deleted = get_manager(request).delete_job(job_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Job not found.")
    return {"deleted": True, "id": job_id}


@router.post("/queue/pause")
def pause_queue_route(request: Request) -> dict[str, Any]:
    return get_manager(request).pause_queue()


@router.post("/queue/resume")
def resume_queue_route(request: Request) -> dict[str, Any]:
    return get_manager(request).resume_queue()


@router.get("/batches")
def list_batches_route(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
) -> dict[str, Any]:
    return get_manager(request).list_batches(page=page, page_size=page_size)


@router.get("/batches/{batch_id}")
def get_batch_route(batch_id: str, request: Request) -> dict[str, Any]:
    batch = get_manager(request).get_batch(batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Batch not found.")
    return batch


@router.post("/batches/{batch_id}/cancel")
def cancel_batch_route(batch_id: str, request: Request) -> dict[str, Any]:
    batch = get_manager(request).cancel_batch(batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Batch not found.")
    return batch


@router.post("/batches/{batch_id}/retry")
def retry_batch_route(batch_id: str, request: Request) -> dict[str, Any]:
    batch = get_manager(request).retry_batch_failed(batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Batch not found.")
    return batch


def _build_zip_export(
    request: Request,
    job_ids: list[str],
    archive_name: str,
) -> FileResponse:
    p = get_paths(request)
    m = get_manager(request)
    files_to_zip: list[tuple[Path, str]] = []
    seen_names: set[str] = set()

    for jid in job_ids:
        info = m.get_job_paths(jid)
        if info is None:
            continue
        fname, _, out_p, _ = info
        if out_p is not None and out_p.is_file():
            stem = Path(fname).stem
            arc_name = f"geminiclearframe_{stem}{out_p.suffix}"
            if arc_name in seen_names:
                arc_name = f"geminiclearframe_{stem}_{jid[:6]}{out_p.suffix}"
            seen_names.add(arc_name)
            files_to_zip.append((out_p, arc_name))

    if not files_to_zip:
        raise HTTPException(status_code=404, detail="No completed outputs available for export.")

    p.exports_dir.mkdir(parents=True, exist_ok=True)
    safe_zip_name = sanitize_filename(archive_name)
    if not safe_zip_name.lower().endswith(".zip"):
        safe_zip_name = f"{safe_zip_name}.zip"
    zip_path = p.exports_dir / f"export_{uuid.uuid4().hex[:10]}.zip"
    tmp_zip = zip_path.with_suffix(".tmp")
    with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_STORED) as zf:
        for src_p, arc_name in files_to_zip:
            zf.write(src_p, arcname=arc_name)
    tmp_zip.replace(zip_path)
    return FileResponse(
        path=zip_path,
        media_type="application/zip",
        filename=safe_zip_name,
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.get("/batches/{batch_id}/export")
def export_batch_route(batch_id: str, request: Request) -> FileResponse:
    batch = get_manager(request).get_batch(batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Batch not found.")
    job_ids = [j["id"] for j in batch["jobs"]]
    return _build_zip_export(request, job_ids, f"{batch['name']}.zip")


@router.post("/export")
def export_jobs_post_route(payload: ExportRequest, request: Request) -> FileResponse:
    return _build_zip_export(request, payload.job_ids, payload.filename)


@router.get("/export")
def export_jobs_get_route(
    request: Request,
    job_id: str | None = Query(default=None),
    batch_id: str | None = Query(default=None),
) -> FileResponse:
    if job_id:
        return job_output_route(job_id=job_id, request=request, download=True)
    if batch_id:
        return export_batch_route(batch_id=batch_id, request=request)
    raise HTTPException(status_code=400, detail="Provide job_id or batch_id.")
