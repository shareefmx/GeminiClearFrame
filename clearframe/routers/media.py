from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import ValidationError

from clearframe.media_editor import probe_media, resolve_output_ext
from clearframe.metadata import inspect_media_provenance
from clearframe.routers.common import (
    MIME_MAP,
    check_c2pa_before_mutation,
    get_manager,
    get_paths,
    sanitize_filename,
    stream_upload_to_path,
)
from clearframe.schemas import (
    BatchSubmitRequest,
    ImageJobOptions,
    ProcessStagedRequest,
    VideoJobOptions,
)
from clearframe.watermark.pipeline import inspect_media_watermark

router = APIRouter(prefix="/api", tags=["media"])


def _validate_job_options(media_type: str, raw_opts: dict[str, Any]) -> dict[str, Any]:
    if media_type == "image":
        try:
            validated = ImageJobOptions(**raw_opts).model_dump()
        except ValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    else:
        try:
            validated = VideoJobOptions(**raw_opts).model_dump()
        except ValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        resolve_output_ext(
            media_type,
            ".png" if media_type == "image" else ".mp4",
            validated.get("edit", {}).get("output_format"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return validated


@router.post("/media/upload", status_code=201)
async def upload_media_route(
    request: Request,
    file: Annotated[UploadFile, File(...)],
) -> dict[str, Any]:
    """Upload & stage media for inspection, preview, and processing configuration."""
    p = get_paths(request)
    m = get_manager(request)
    safe_name = sanitize_filename(file.filename)
    media_id = str(uuid.uuid4())
    stage_dir = p.staged_dir / media_id
    stage_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = stage_dir / "upload.tmp"

    try:
        media_type, canonical_ext, total_size, digest = await stream_upload_to_path(file, tmp_path)
        final_path = stage_dir / f"input{canonical_ext}"
        tmp_path.replace(final_path)
        info = probe_media(final_path, media_type)
        provenance = inspect_media_provenance(final_path, media_type, include_visible_scan=True)
    except HTTPException:
        shutil.rmtree(stage_dir, ignore_errors=True)
        raise
    except Exception as exc:
        shutil.rmtree(stage_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail=f"Media staging failed: {exc}") from exc

    return m.stage_media(
        media_id=media_id,
        filename=safe_name,
        media_type=media_type,
        ext=canonical_ext,
        size_bytes=total_size,
        sha256=digest,
        file_path=final_path,
        info=info,
        provenance=provenance,
    )


@router.get("/media/{media_id}/preview")
def preview_staged_media(media_id: str, request: Request) -> FileResponse:
    staged = get_manager(request).get_staged_media(media_id)
    if staged is None:
        raise HTTPException(status_code=404, detail="Staged media not found.")
    fp: Path = staged["file_path"]
    if not fp.is_file():
        raise HTTPException(status_code=404, detail="Staged media file missing.")
    return FileResponse(
        path=fp,
        media_type=MIME_MAP.get(fp.suffix.lower(), "application/octet-stream"),
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.post("/media/inspect")
async def inspect_media_route(
    request: Request,
    file: Annotated[UploadFile | None, File()] = None,
    media_id: Annotated[str | None, Form()] = None,
    job_id: Annotated[str | None, Form()] = None,
    source: Annotated[str, Form()] = "input",
) -> dict[str, Any]:
    """Inspect uploaded, staged, or job media dimensions, provenance, and watermark evidence."""
    m = get_manager(request)
    p = get_paths(request)

    if media_id:
        staged = m.get_staged_media(media_id)
        if staged is None or not staged["file_path"].is_file():
            raise HTTPException(status_code=404, detail="Staged media not found.")
        fp = staged["file_path"]
        mt = staged["media_type"]
        return {
            "media_id": media_id,
            "filename": staged["filename"],
            "media_type": mt,
            "size_bytes": staged["size_bytes"],
            "sha256": staged["sha256"],
            "info": probe_media(fp, mt),
            "provenance": inspect_media_provenance(fp, mt, include_visible_scan=True),
        }

    if job_id:
        info = m.get_job_paths(job_id)
        if info is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        fname, in_p, out_p, mt = info
        target = out_p if (source == "output" and out_p and out_p.is_file()) else in_p
        if not target.is_file():
            raise HTTPException(status_code=404, detail="Media file not found.")
        return {
            "job_id": job_id,
            "filename": fname,
            "media_type": mt,
            "size_bytes": target.stat().st_size,
            "info": probe_media(target, mt),
            "provenance": inspect_media_provenance(target, mt, include_visible_scan=True),
        }

    if file is None:
        raise HTTPException(status_code=400, detail="Provide file, media_id, or job_id.")

    temp_dir = p.staged_dir / f"inspect_{uuid.uuid4().hex[:12]}"
    temp_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = temp_dir / "inspect.tmp"
    try:
        mt, ext, size_bytes, digest = await stream_upload_to_path(file, tmp_path)
        target = temp_dir / f"sample{ext}"
        tmp_path.replace(target)
        return {
            "filename": sanitize_filename(file.filename),
            "media_type": mt,
            "size_bytes": size_bytes,
            "sha256": digest,
            "info": probe_media(target, mt),
            "provenance": inspect_media_provenance(target, mt, include_visible_scan=True),
        }
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


@router.post("/watermark/inspect")
def inspect_watermark_route(
    request: Request,
    media_id: str | None = Query(default=None),
    job_id: str | None = Query(default=None),
    threshold: float = Query(default=0.25, ge=0.0, le=1.0),
    region: str = Query(default=""),
) -> dict[str, Any]:
    m = get_manager(request)
    if media_id:
        staged = m.get_staged_media(media_id)
        if staged is None or not staged["file_path"].is_file():
            raise HTTPException(status_code=404, detail="Staged media not found.")
        det = inspect_media_watermark(
            staged["file_path"],
            staged["media_type"],
            threshold=threshold,
            region=region,
        )
        return {"media_id": media_id, "detection": det.to_dict()}

    if job_id:
        paths_info = m.get_job_paths(job_id)
        if paths_info is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        _, in_p, _, mt = paths_info
        det = inspect_media_watermark(in_p, mt, threshold=threshold, region=region)
        return {"job_id": job_id, "detection": det.to_dict()}

    raise HTTPException(status_code=400, detail="Provide media_id or job_id.")


def _queue_from_staged(
    request: Request,
    media_id: str,
    raw_opts: dict[str, Any],
    *,
    expected_type: str | None = None,
    batch_id: str | None = None,
) -> dict[str, Any]:
    p = get_paths(request)
    m = get_manager(request)
    staged = m.get_staged_media(media_id)
    if staged is None or not staged["file_path"].is_file():
        raise HTTPException(status_code=404, detail=f"Staged media '{media_id}' not found.")
    media_type = staged["media_type"]
    if expected_type and media_type != expected_type:
        raise HTTPException(
            status_code=400,
            detail=f"Expected {expected_type} media, got {media_type}.",
        )
    validated_opts = _validate_job_options(media_type, raw_opts)
    check_c2pa_before_mutation(staged["file_path"], media_type, validated_opts)

    job_id = str(uuid.uuid4())
    job_dir = p.jobs_dir / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    dest_input = job_dir / f"input{staged['ext']}"
    try:
        shutil.copy2(staged["file_path"], dest_input)
    except Exception as exc:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail=f"Failed to stage job input: {exc}") from exc

    return m.create_job(
        job_id=job_id,
        filename=staged["filename"],
        media_type=media_type,
        ext=staged["ext"],
        size_bytes=staged["size_bytes"],
        sha256=staged["sha256"],
        options=validated_opts,
        input_path=dest_input,
        batch_id=batch_id,
        input_info=staged["info"],
        original_metadata=staged["metadata"],
        provenance_summary=staged["provenance"],
    )


@router.post("/images/process", status_code=202)
def process_image_route(payload: ProcessStagedRequest, request: Request) -> dict[str, Any]:
    return _queue_from_staged(request, payload.media_id, payload.options, expected_type="image")


@router.post("/videos/process", status_code=202)
def process_video_route(payload: ProcessStagedRequest, request: Request) -> dict[str, Any]:
    return _queue_from_staged(request, payload.media_id, payload.options, expected_type="video")


@router.post("/batches", status_code=202)
def create_batch_route(payload: BatchSubmitRequest, request: Request) -> dict[str, Any]:
    m = get_manager(request)
    batch_id = str(uuid.uuid4())
    m.create_batch(batch_id, payload.name, len(payload.items), payload.shared_options)
    jobs: list[dict[str, Any]] = []
    for item in payload.items:
        merged_opts = json.loads(json.dumps(payload.shared_options))
        if item.options:
            for k, v in item.options.items():
                if isinstance(v, dict) and isinstance(merged_opts.get(k), dict):
                    merged_opts[k].update(v)
                else:
                    merged_opts[k] = v
        if payload.confirm_c2pa_invalidation:
            merged_opts["confirm_c2pa_invalidation"] = True
        job = _queue_from_staged(request, item.media_id, merged_opts, batch_id=batch_id)
        jobs.append(job)
    return m.get_batch(batch_id) or {"id": batch_id, "jobs": jobs}
