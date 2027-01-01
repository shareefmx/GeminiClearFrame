from __future__ import annotations

import shutil
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile

from clearframe.engines import EngineError, apply_custom_metadata, read_media_metadata
from clearframe.metadata import inspect_media_provenance, strip_selective_metadata
from clearframe.routers.common import (
    get_manager,
    get_paths,
    sanitize_filename,
    stream_upload_to_path,
)
from clearframe.schemas import MetadataEditRequest, MetadataFields

router = APIRouter(prefix="/api", tags=["metadata"])


@router.get("/jobs/{job_id}/metadata")
def job_metadata_route(job_id: str, request: Request) -> dict[str, Any]:
    paths_info = get_manager(request).get_job_paths(job_id)
    if paths_info is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    _, in_path, out_path, media_type = paths_info
    in_prov = (
        inspect_media_provenance(in_path, media_type, include_visible_scan=True)
        if in_path.is_file()
        else {}
    )
    out_prov = (
        inspect_media_provenance(out_path, media_type, include_visible_scan=False)
        if out_path and out_path.is_file()
        else {}
    )
    return {
        "exiftool_available": shutil.which("exiftool") is not None,
        "input_metadata": read_media_metadata(in_path) or in_prov.get("all_tags", {}),
        "output_metadata": (
            (read_media_metadata(out_path) or out_prov.get("all_tags", {}))
            if out_path and out_path.is_file()
            else {}
        ),
        "input_provenance": in_prov,
        "output_provenance": out_prov,
    }


@router.post("/jobs/{job_id}/metadata")
def update_job_metadata_route(
    job_id: str,
    payload: MetadataFields,
    request: Request,
) -> dict[str, Any]:
    m = get_manager(request)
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


@router.get("/metadata/inspect")
def metadata_inspect_get_route(
    request: Request,
    job_id: str | None = Query(default=None),
    media_id: str | None = Query(default=None),
    source: str = Query(default="input"),
) -> dict[str, Any]:
    m = get_manager(request)
    if job_id:
        paths_info = m.get_job_paths(job_id)
        if paths_info is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        filename, in_path, out_path, media_type = paths_info
        target = out_path if source == "output" and out_path and out_path.is_file() else in_path
        if not target.is_file():
            raise HTTPException(status_code=404, detail="Media file not found.")
        return {
            "job_id": job_id,
            "source": source,
            "filename": filename,
            "media_type": media_type,
            "provenance": inspect_media_provenance(target, media_type, include_visible_scan=True),
        }

    if media_id:
        staged = m.get_staged_media(media_id)
        if staged is None or not staged["file_path"].is_file():
            raise HTTPException(status_code=404, detail="Staged media not found.")
        return {
            "media_id": media_id,
            "filename": staged["filename"],
            "media_type": staged["media_type"],
            "provenance": inspect_media_provenance(
                staged["file_path"], staged["media_type"], include_visible_scan=True
            ),
        }

    raise HTTPException(status_code=400, detail="Provide job_id or media_id.")


@router.post("/metadata/inspect")
async def metadata_inspect_post_route(
    request: Request,
    file: Annotated[UploadFile | None, File()] = None,
    job_id: Annotated[str | None, Form()] = None,
    media_id: Annotated[str | None, Form()] = None,
    source: Annotated[str, Form()] = "input",
) -> dict[str, Any]:
    if job_id or media_id:
        return metadata_inspect_get_route(request, job_id=job_id, media_id=media_id, source=source)
    if file is None:
        raise HTTPException(status_code=400, detail="Provide file, job_id, or media_id.")

    p = get_paths(request)
    temp_dir = p.staged_dir / f"meta_{uuid.uuid4().hex[:12]}"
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
            "provenance": inspect_media_provenance(target, mt, include_visible_scan=True),
        }
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


@router.post("/metadata/edit")
def metadata_edit_route(payload: MetadataEditRequest, request: Request) -> dict[str, Any]:
    m = get_manager(request)
    target_path = None
    media_type = "image"

    if payload.job_id:
        paths_info = m.get_job_paths(payload.job_id)
        if paths_info is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        _, _, out_path, media_type = paths_info
        if out_path is None or not out_path.is_file():
            raise HTTPException(
                status_code=409,
                detail="Processed output must exist before editing metadata.",
            )
        target_path = out_path
    elif payload.media_id:
        staged = m.get_staged_media(payload.media_id)
        if staged is None or not staged["file_path"].is_file():
            raise HTTPException(status_code=404, detail="Staged media not found.")
        target_path = staged["file_path"]
        media_type = staged["media_type"]
    else:
        raise HTTPException(status_code=400, detail="Provide job_id or media_id.")

    privacy_dict = payload.privacy.model_dump()
    meta_dict = payload.metadata.model_dump()
    has_meta = any(str(v or "").strip() for v in meta_dict.values())

    # Guard C2PA manifest before writing custom metadata if unconfirmed
    if has_meta and not payload.privacy.confirm_c2pa_invalidation:
        prov = inspect_media_provenance(target_path, media_type, include_visible_scan=False)
        if prov.get("c2pa", {}).get("present"):
            raise HTTPException(
                status_code=409,
                detail={
                    "error": "c2pa_invalidation_warning",
                    "requires_confirmation": True,
                    "message": (
                        "Editing metadata on a C2PA-signed file may invalidate Content "
                        "Credentials. Confirm before proceeding."
                    ),
                },
            )

    try:
        strip_res = strip_selective_metadata(target_path, media_type, privacy_dict)
        wrote_meta = (
            apply_custom_metadata(target_path, media_type, meta_dict) if has_meta else False
        )
    except EngineError as exc:
        msg = str(exc)
        status_code = 409 if "C2PA Content Credentials" in msg else 400
        raise HTTPException(status_code=status_code, detail=msg) from exc

    if payload.job_id and (strip_res.get("changed") or wrote_meta):
        m.append_event(
            payload.job_id, "info", "Updated metadata / privacy controls on output.", None
        )

    return {
        "updated": bool(strip_res.get("changed") or wrote_meta),
        "privacy_result": strip_res,
        "provenance": inspect_media_provenance(target_path, media_type, include_visible_scan=False),
    }
