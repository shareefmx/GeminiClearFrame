import json
import logging
from dataclasses import asdict
from typing import Any

from app.core.config import Settings
from app.models.db import Evidence, Job, get_session_factory
from app.models.schemas import EvidenceItem
from app.services.c2pa_reader import read_c2pa
from app.services.events import append_job_event
from app.services.exif_reader import read_image_metadata
from app.services.storage import resolve_upload_path
from app.services.verdict import evaluate_verdict
from app.services.video_reader import read_video_metadata
from app.services.watermark_detector import detect_visible_watermark

logger = logging.getLogger(__name__)


def _sanitize_tags(raw: dict[str, Any]) -> dict[str, Any]:
    """Strip internal filesystem fields like SourceFile/Directory from ExifTool tags."""
    blocked = {"SourceFile", "System:Directory", "System:FileName", "Directory"}
    cleaned: dict[str, Any] = {}
    for k, v in raw.items():
        if k in blocked or k.endswith(":Directory"):
            continue
        cleaned[k] = v
    return cleaned


def run_inspection_job(job_id: str, settings: Settings) -> None:
    session_factory = get_session_factory(settings)
    with session_factory() as db:
        job = db.get(Job, job_id)
        if job is None or not job.storage_key:
            return

        job.status = "running"
        db.commit()

        append_job_event(
            db,
            job_id,
            level="info",
            step="pipeline",
            message="Inspection pipeline started.",
            progress=25,
        )

        try:
            file_path = resolve_upload_path(settings, job.storage_key)

            # 1. C2PA manifest & signature verification
            append_job_event(
                db,
                job_id,
                level="info",
                step="c2pa_read",
                message="Reading C2PA manifest store and verifying signatures.",
                progress=35,
            )
            c2pa_res = read_c2pa(file_path)
            if not c2pa_res.manifest_present:
                c2pa_msg = "No C2PA manifest found."
                c2pa_level = "info"
            elif c2pa_res.manifest_valid:
                c2pa_msg = f"C2PA validation completed ({c2pa_res.validation_state})."
                c2pa_level = "success"
            else:
                c2pa_msg = "C2PA manifest present but validation failed: " + (
                    "; ".join(c2pa_res.failure_reasons) or "invalid signature/hash"
                )
                c2pa_level = "warning"

            append_job_event(
                db,
                job_id,
                level=c2pa_level,  # type: ignore[arg-type]
                step="c2pa_validation",
                message=c2pa_msg,
                progress=50,
            )

            # 2. EXIF / XMP / IPTC / PNG chunk metadata
            append_job_event(
                db,
                job_id,
                level="info",
                step="metadata_read",
                message="Extracting EXIF, XMP, IPTC, and PNG metadata.",
                progress=65,
            )
            meta_res = read_image_metadata(file_path, settings, job.mime)

            all_evidence: list[EvidenceItem] = [*c2pa_res.evidence, *meta_res.evidence]
            sanitized_tags = _sanitize_tags(meta_res.tags)
            if meta_res.png_chunks:
                sanitized_tags["png_text_chunks"] = meta_res.png_chunks

            # 3. Video container metadata (if video)
            if job.mime.startswith("video/"):
                append_job_event(
                    db,
                    job_id,
                    level="info",
                    step="video_container",
                    message="Inspecting video container and stream metadata with ffprobe.",
                    progress=75,
                )
                video_res = read_video_metadata(file_path, settings)
                all_evidence.extend(video_res.evidence)
                sanitized_tags["video_container"] = video_res.container_info

            # 4. Read-only visible Gemini/Veo watermark check
            append_job_event(
                db,
                job_id,
                level="info",
                step="watermark_detection",
                message="Scanning bottom-right region for visible Gemini/Veo watermarks.",
                progress=85,
            )
            wm_res = detect_visible_watermark(file_path, job.mime, settings)
            if wm_res.detected and wm_res.evidence is not None:
                all_evidence.append(wm_res.evidence)
                append_job_event(
                    db,
                    job_id,
                    level="warning",
                    step="watermark_detection",
                    message=(
                        f"Detected visible {wm_res.kind} in bottom-right region "
                        f"(match score {wm_res.confidence:.2f})."
                    ),
                    progress=90,
                )
            else:
                append_job_event(
                    db,
                    job_id,
                    level="info",
                    step="watermark_detection",
                    message="No visible Gemini/Veo corner watermark matched.",
                    progress=90,
                )

            # 5. Pure verdict evaluation
            verdict_eval = evaluate_verdict(all_evidence, c2pa_res)
            append_job_event(
                db,
                job_id,
                level="info",
                step="verdict",
                message=f"Verdict evaluated: {verdict_eval.verdict}.",
                progress=95,
            )

            # 6. Persist results
            db.query(Evidence).filter(Evidence.job_id == job_id).delete()
            for item in all_evidence:
                db.add(
                    Evidence(
                        job_id=job_id,
                        source=item.source,
                        field=item.field,
                        value=item.value,
                        strength=item.strength,
                    )
                )

            c2pa_summary = (
                c2pa_res.raw_summary
                if c2pa_res.raw_summary
                else {
                    "manifest_present": c2pa_res.manifest_present,
                    "manifest_valid": c2pa_res.manifest_valid,
                    "signature_trusted": c2pa_res.signature_trusted,
                    "validation_state": c2pa_res.validation_state,
                    "failure_reasons": c2pa_res.failure_reasons,
                }
            )
            wm_summary = {
                "detected": wm_res.detected,
                "kind": wm_res.kind,
                "confidence": wm_res.confidence,
                "frames_sampled": wm_res.frames_sampled,
                "box": asdict(wm_res.box) if wm_res.box else None,
            }

            job.c2pa_json = json.dumps(c2pa_summary)
            job.metadata_json = json.dumps(sanitized_tags, default=str)
            job.watermark_json = json.dumps(wm_summary)
            job.verdict = verdict_eval.verdict
            job.explanation = verdict_eval.explanation
            job.status = "completed"
            db.commit()

            done_level = (
                "success"
                if verdict_eval.verdict in {"no_markers_found", "ai_generated", "ai_edited"}
                else "warning"
            )
            append_job_event(
                db,
                job_id,
                level=done_level,  # type: ignore[arg-type]
                step="completed",
                message=f"Inspection completed ({verdict_eval.verdict}).",
                progress=100,
            )
        except Exception as exc:
            logger.exception("Inspection pipeline failed for job %s", job_id)
            job.status = "failed"
            job.error_message = str(exc) or "Inspection failed."
            db.commit()
            append_job_event(
                db,
                job_id,
                level="error",
                step="error",
                message=f"Inspection failed: {job.error_message}",
                progress=100,
            )
