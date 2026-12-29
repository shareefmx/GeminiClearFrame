import contextlib
import json
import os
import shutil
import subprocess
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models.db import Job, OutputFile
from app.models.schemas import (
    CleanCategory,
    CleanResponse,
    EvidenceItem,
    PrivacyFieldPreviewSchema,
    PrivacyPreviewResponseSchema,
    TagDiffItem,
)
from app.services.c2pa_reader import read_c2pa
from app.services.events import append_job_event
from app.services.exif_reader import read_image_metadata
from app.services.storage import (
    compute_sha256,
    resolve_output_path,
    resolve_upload_path,
)
from app.services.video_reader import read_video_metadata

# Explicit allowlist of personal-metadata tag assignments passed to ExifTool.
# Never use -all= or blanket metadata stripping.
ALLOWLIST_EXIFTOOL_FLAGS: dict[CleanCategory, tuple[str, ...]] = {
    "gps": (
        "-GPS:all=",
        "-XMP:GPSLatitude=",
        "-XMP:GPSLongitude=",
        "-XMP:GPSAltitude=",
        "-XMP:GPSDateTime=",
        "-Keys:GPSCoordinates=",
        "-QuickTime:GPSCoordinates=",
        "-UserData:GPSCoordinates=",
        "-ItemList:GPSCoordinates=",
        "-QuickTime:LocationInformation=",
        "-Keys:LocationInformation=",
    ),
    "serial": (
        "-EXIF:SerialNumber=",
        "-EXIF:InternalSerialNumber=",
        "-EXIF:CameraSerialNumber=",
        "-EXIF:BodySerialNumber=",
        "-EXIF:LensSerialNumber=",
        "-XMP:SerialNumber=",
        "-XMP:LensSerialNumber=",
        "-MakerNotes:SerialNumber=",
        "-MakerNotes:InternalSerialNumber=",
    ),
    "owner": (
        "-EXIF:Artist=",
        "-EXIF:OwnerName=",
        "-EXIF:CameraOwnerName=",
        "-EXIF:Copyright=",
        "-EXIF:XPAuthor=",
        "-IPTC:By-line=",
        "-IPTC:By-lineTitle=",
        "-IPTC:Contact=",
        "-IPTC:CopyrightNotice=",
        "-XMP:Creator=",
        "-XMP:Rights=",
        "-XMP:OwnerName=",
        "-XMP:AuthorsPosition=",
        "-XMP:Email=",
        "-XMP:Phone=",
        "-Keys:Author=",
        "-UserData:Author=",
        "-QuickTime:Author=",
    ),
    "comments": (
        "-EXIF:UserComment=",
        "-EXIF:ImageDescription=",
        "-XMP:Description=",
        "-IPTC:Caption-Abstract=",
    ),
}

_CATEGORY_TAG_NAMES: dict[CleanCategory, set[str]] = {
    "gps": {
        "gpslatitude",
        "gpslatituderef",
        "gpslongitude",
        "gpslongituderef",
        "gpsaltitude",
        "gpsaltituderef",
        "gpstimestamp",
        "gpsdatestamp",
        "gpsposition",
        "gpscoordinates",
        "locationinformation",
    },
    "serial": {
        "serialnumber",
        "internalserialnumber",
        "cameraserialnumber",
        "bodyserialnumber",
        "lensserialnumber",
    },
    "owner": {
        "artist",
        "ownername",
        "cameraownername",
        "copyright",
        "xpauthor",
        "by-line",
        "by-linetitle",
        "contact",
        "copyrightnotice",
        "creator",
        "rights",
        "authorsposition",
        "email",
        "phone",
        "author",
    },
    "comments": {
        "usercomment",
        "imagedescription",
        "description",
        "caption-abstract",
    },
}

_CATEGORY_DESCRIPTIONS: dict[CleanCategory, str] = {
    "gps": "Geographic latitude, longitude, altitude, or location coordinates",
    "serial": "Hardware camera body or lens serial identifier",
    "owner": "Creator, artist, owner name, copyright, or contact details",
    "comments": "Non-AI personal image description or user comment field",
}

_IGNORED_DIFF_KEYS = {
    "SourceFile",
    "System:FileName",
    "System:Directory",
    "System:FileSize",
    "System:FileModifyDate",
    "System:FileAccessDate",
    "System:FileInodeChangeDate",
    "System:FilePermissions",
    "File:FileName",
    "File:Directory",
}

_AI_PROTECTED_KEYWORDS = (
    "stable diffusion",
    "comfyui",
    "automatic1111",
    "midjourney",
    "dall-e",
    "firefly",
    "imagen",
    "gemini",
    "veo",
    "sora",
    "runway",
    "trainedalgorithmicmedia",
    "compositewithtrainedalgorithmicmedia",
    "steps:",
    "sampler:",
)


@dataclass(frozen=True)
class ProvenanceSnapshot:
    c2pa_present: bool
    evidence_set: set[tuple[str, str, str, str]]
    tags: dict[str, str]


def _extract_snapshot(path: Path, mime: str, settings: Settings) -> ProvenanceSnapshot:
    c2pa_res = read_c2pa(path)
    meta_res = read_image_metadata(path, settings, mime)
    all_evidence: list[EvidenceItem] = [*c2pa_res.evidence, *meta_res.evidence]
    if mime.startswith("video/"):
        video_res = read_video_metadata(path, settings)
        all_evidence.extend(video_res.evidence)

    ev_set = {
        (str(item.source), item.field, item.value, str(item.strength)) for item in all_evidence
    }
    clean_tags: dict[str, str] = {}
    for k, v in meta_res.tags.items():
        if k in _IGNORED_DIFF_KEYS or k.endswith(":Directory") or k.endswith(":FileName"):
            continue
        clean_tags[k] = str(v)
    return ProvenanceSnapshot(
        c2pa_present=c2pa_res.manifest_present,
        evidence_set=ev_set,
        tags=clean_tags,
    )


def _tag_category(tag_key: str) -> CleanCategory | None:
    short_name = tag_key.split(":")[-1].lower()
    for cat, names in _CATEGORY_TAG_NAMES.items():
        if short_name in names:
            return cat
    return None


def _tag_matches_categories(tag_key: str, categories: list[CleanCategory]) -> bool:
    cat = _tag_category(tag_key)
    return cat is not None and cat in categories


def _is_ai_comment(val: str) -> bool:
    lowered = val.lower()
    return any(kw in lowered for kw in _AI_PROTECTED_KEYWORDS)


def preview_cleanup_fields(
    job_id: str,
    settings: Settings,
    db: Session,
) -> PrivacyPreviewResponseSchema:
    job = db.get(Job, job_id)
    if job is None or not job.storage_key:
        raise AppError(
            code="JOB_NOT_FOUND",
            message=f"Job '{job_id}' or its media file was not found.",
            hint="Upload and inspect a file before previewing privacy cleanup.",
            status_code=404,
        )

    original_path = resolve_upload_path(settings, job.storage_key)
    if not original_path.exists():
        raise AppError(
            code="MEDIA_NOT_FOUND",
            message="Stored media file could not be located on disk.",
            hint="Re-upload the file and inspect it again.",
            status_code=404,
        )

    snap = _extract_snapshot(original_path, job.mime, settings)
    removable: list[PrivacyFieldPreviewSchema] = []
    protected: list[str] = []

    if snap.c2pa_present:
        protected.append("C2PA Manifest Store (cryptographically bound)")

    for ev in sorted(snap.evidence_set):
        protected.append(f"{ev[0]}:{ev[1]}")

    for key, val in sorted(snap.tags.items()):
        cat = _tag_category(key)
        if cat is None:
            continue
        if cat == "comments" and _is_ai_comment(val):
            protected.append(key)
            continue
        removable.append(
            PrivacyFieldPreviewSchema(
                category=cat,
                tag=key,
                value=val[:200],
                description=_CATEGORY_DESCRIPTIONS[cat],
            )
        )

    if snap.c2pa_present:
        return PrivacyPreviewResponseSchema(
            job_id=job_id,
            eligible=False,
            c2pa_present=True,
            reason=(
                "C2PA manifest present: modifying metadata would break its cryptographic signature."
            ),
            removable_fields=removable,
            protected_fields=protected,
        )

    return PrivacyPreviewResponseSchema(
        job_id=job_id,
        eligible=True,
        c2pa_present=False,
        removable_fields=removable,
        protected_fields=protected,
    )


def _build_diff(
    before_tags: dict[str, str],
    after_tags: dict[str, str],
    categories: list[CleanCategory],
) -> tuple[list[TagDiffItem], list[str]]:
    diff: list[TagDiffItem] = []
    removed_tags: list[str] = []

    for key, before_val in sorted(before_tags.items()):
        after_val = after_tags.get(key)
        if after_val is None and _tag_matches_categories(key, categories):
            removed_tags.append(key)
            diff.append(TagDiffItem(tag=key, before=before_val, after=None, status="removed"))
        elif after_val is not None and (
            "digitalsourcetype" in key.lower()
            or "software" in key.lower()
            or "creatortool" in key.lower()
            or "parameters" in key.lower()
            or "prompt" in key.lower()
            or "workflow" in key.lower()
        ):
            diff.append(
                TagDiffItem(tag=key, before=before_val, after=after_val, status="preserved")
            )

    return diff, removed_tags


def clean_job_metadata(
    job_id: str,
    categories: list[CleanCategory],
    settings: Settings,
    db: Session,
) -> CleanResponse:
    job = db.get(Job, job_id)
    if job is None:
        raise AppError(
            code="JOB_NOT_FOUND",
            message=f"Inspection job '{job_id}' was not found.",
            hint="Inspect a file before running privacy cleanup.",
            status_code=404,
        )

    if not job.storage_key:
        raise AppError(
            code="MEDIA_NOT_FOUND",
            message="Original media file is no longer available.",
            hint="Re-upload the file to inspect and clean it.",
            status_code=404,
        )

    original_path = resolve_upload_path(settings, job.storage_key)
    if not original_path.exists():
        raise AppError(
            code="MEDIA_NOT_FOUND",
            message="Stored original file could not be found on disk.",
            hint="Re-upload the file and try again.",
            status_code=404,
        )

    # 1. Hard guard: reject with 409 if the file carries ANY C2PA manifest
    c2pa_check = read_c2pa(original_path)
    if c2pa_check.manifest_present:
        raise AppError(
            code="C2PA_PROTECTED",
            message="Cannot clean metadata on a file with an embedded C2PA manifest.",
            hint="Editing metadata would break or alter the cryptographic C2PA signature.",
            status_code=409,
        )

    exiftool_path = shutil.which(settings.exiftool_bin)
    if not exiftool_path:
        raise AppError(
            code="EXIFTOOL_MISSING",
            message="ExifTool is required for allowlisted metadata removal.",
            hint="Install ExifTool and verify GET /api/health.",
            status_code=500,
        )

    unique_cats = list(dict.fromkeys(categories))
    before_snap = _extract_snapshot(original_path, job.mime, settings)

    # Protect AI-related comments from removal if "comments" category is requested
    if "comments" in unique_cats:
        for key, val in before_snap.tags.items():
            if _tag_category(key) == "comments" and _is_ai_comment(val):
                raise AppError(
                    code="PROVENANCE_PROTECTED",
                    message=f"Comment field '{key}' contains AI-related provenance metadata.",
                    hint="Deselect comments to clean only GPS, serial, or owner tags.",
                    status_code=409,
                )

    append_job_event(
        db,
        job_id,
        level="info",
        step="cleanup_started",
        message=f"Starting verified metadata cleanup for: {', '.join(unique_cats)}.",
        progress=100,
    )

    settings.outputs_dir.mkdir(parents=True, exist_ok=True)
    ext = original_path.suffix
    fd, tmp_name = tempfile.mkstemp(prefix=".clean_", suffix=ext, dir=settings.outputs_dir)
    os.close(fd)
    tmp_out = Path(tmp_name)

    try:
        shutil.copy2(original_path, tmp_out)

        flags: list[str] = []
        for cat in unique_cats:
            flags.extend(ALLOWLIST_EXIFTOOL_FLAGS[cat])

        cmd = [exiftool_path, "-overwrite_original", "-m", *flags, str(tmp_out)]
        try:
            proc = subprocess.run(  # noqa: S603
                cmd,
                capture_output=True,
                text=True,
                timeout=settings.subprocess_timeout_seconds,
                shell=False,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise AppError(
                code="CLEANUP_TIMEOUT",
                message="ExifTool timed out during metadata cleanup.",
                hint="Retry cleanup or verify media integrity.",
                status_code=504,
            ) from exc

        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "ExifTool cleanup failed").strip()
            raise AppError(
                code="CLEANUP_ERROR",
                message=f"Metadata cleanup failed: {err}",
                hint="The original file remains untouched.",
                status_code=422,
            )

        after_snap = _extract_snapshot(tmp_out, job.mime, settings)

        if before_snap.c2pa_present != after_snap.c2pa_present:
            raise AppError(
                code="CLEANUP_VERIFICATION_FAILED",
                message="C2PA state changed unexpectedly during cleanup verification.",
                hint="Output was discarded and the original file remains untouched.",
                status_code=500,
            )

        if before_snap.evidence_set != after_snap.evidence_set:
            raise AppError(
                code="CLEANUP_VERIFICATION_FAILED",
                message=(
                    "AI provenance verification failed: cleaned output evidence did not "
                    "match original AI evidence."
                ),
                hint="The output copy was deleted to preserve provenance integrity.",
                status_code=500,
            )

        remaining = [key for key in after_snap.tags if _tag_matches_categories(key, unique_cats)]
        if remaining:
            raise AppError(
                code="CLEANUP_VERIFICATION_FAILED",
                message=(
                    f"Requested personal metadata remained after cleanup: {', '.join(remaining)}"
                ),
                hint="Output copy was deleted. Original file remains untouched.",
                status_code=500,
            )

        output_name = f"{uuid.uuid4().hex}_clean{ext}"
        final_out = resolve_output_path(settings, output_name)
        tmp_out.replace(final_out)

        output_sha256 = compute_sha256(final_out)
        diff, removed_tags = _build_diff(before_snap.tags, after_snap.tags, unique_cats)

        for prev_out in list(job.outputs):
            with contextlib.suppress(AppError):
                resolve_output_path(settings, prev_out.path).unlink(missing_ok=True)
            db.delete(prev_out)

        db.add(
            OutputFile(
                job_id=job_id,
                path=output_name,
                sha256=output_sha256,
                removed_tags=json.dumps(removed_tags),
            )
        )
        db.commit()

        append_job_event(
            db,
            job_id,
            level="success",
            step="cleanup_verified",
            message=(
                f"Cleanup verified: removed {len(removed_tags)} tag(s); "
                f"all {len(before_snap.evidence_set)} AI evidence item(s) preserved."
            ),
            progress=100,
        )

        return CleanResponse(
            job_id=job_id,
            original_sha256=job.sha256,
            output_sha256=output_sha256,
            removed_tags=removed_tags,
            preserved_evidence_count=len(before_snap.evidence_set),
            diff=diff,
            download_url=f"/api/jobs/{job_id}/download",
        )
    except Exception as exc:
        tmp_out.unlink(missing_ok=True)
        msg = exc.message if isinstance(exc, AppError) else (str(exc) or "Cleanup failed.")
        append_job_event(
            db,
            job_id,
            level="error",
            step="cleanup_failed",
            message=msg,
            progress=100,
        )
        raise
