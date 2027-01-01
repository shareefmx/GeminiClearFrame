from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from fastapi import HTTPException, Request, UploadFile

from clearframe.config import AppPaths
from clearframe.jobs import JobManager
from clearframe.metadata import inspect_media_provenance

SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")

MIME_MAP = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".mkv": "video/x-matroska",
}


def get_manager(req: Request) -> JobManager:
    return req.app.state.manager


def get_paths(req: Request) -> AppPaths:
    return req.app.state.paths


def sanitize_filename(raw: str | None) -> str:
    base = Path(raw or "upload").name
    cleaned = SAFE_NAME_RE.sub("_", base).strip("._")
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
        return ("video", ".mkv")
    return None


def _get_size_limits() -> tuple[int, int]:
    import clearframe.server as srv

    return int(srv.MAX_IMAGE_BYTES), int(srv.MAX_VIDEO_BYTES)


async def stream_upload_to_path(
    file: UploadFile,
    dest_tmp: Path,
) -> tuple[str, str, int, str]:
    """Stream an uploaded file safely to disk, validating magic bytes & size limits."""
    max_img_bytes, max_vid_bytes = _get_size_limits()
    total_size = 0
    sha = hashlib.sha256()
    header_buf = bytearray()
    detected: tuple[str, str] | None = None

    with dest_tmp.open("wb") as out_fh:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            if detected is None and len(header_buf) < 128:
                need = 128 - len(header_buf)
                header_buf.extend(chunk[:need])
                detected = detect_media_magic(bytes(header_buf))
                if detected is None and len(header_buf) >= 12:
                    raise HTTPException(
                        status_code=400,
                        detail=(
                            "Unsupported file format. Supported: JPG, PNG, WebP, "
                            "BMP images and MP4, MOV, MKV videos."
                        ),
                    )
            total_size += len(chunk)
            limit = max_img_bytes if detected and detected[0] == "image" else max_vid_bytes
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
    if detected[0] == "image" and total_size > max_img_bytes:
        limit_mb = max_img_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds {limit_mb} MB limit for image files.",
        )

    return detected[0], detected[1], total_size, sha.hexdigest()


def check_c2pa_before_mutation(
    file_path: Path,
    media_type: str,
    options: dict[str, Any],
) -> None:
    """Warn explicitly with 409 if an operation would invalidate a C2PA manifest unconfirmed."""
    if bool(options.get("confirm_c2pa_invalidation")):
        return
    privacy = options.get("privacy")
    if isinstance(privacy, dict) and bool(privacy.get("confirm_c2pa_invalidation")):
        return
    try:
        prov = inspect_media_provenance(file_path, media_type, include_visible_scan=False)
    except Exception:
        return
    if prov.get("c2pa", {}).get("present"):
        raise HTTPException(
            status_code=409,
            detail={
                "error": "c2pa_invalidation_warning",
                "requires_confirmation": True,
                "message": (
                    "This file contains C2PA Content Credentials. Modifying image/video "
                    "pixels or altering metadata will invalidate its cryptographic signature. "
                    "Confirm to proceed."
                ),
            },
        )
