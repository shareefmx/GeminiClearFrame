import json
import logging
import time
from dataclasses import asdict
from typing import Any

from app.adapters.image_adapter import analyze_image
from app.adapters.video_adapter import probe_video_frames
from app.core.config import Settings
from app.models.db import Batch, Evidence, Job, get_session_factory
from app.models.schemas import EvidenceItem
from app.services.c2pa_reader import read_c2pa
from app.services.events import append_job_event
from app.services.exif_reader import read_image_metadata
from app.services.storage import resolve_upload_path
from app.services.verdict import evaluate_verdict
from app.services.video_reader import read_video_metadata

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


def _sync_batch_status(db: Any, batch_id: str | None) -> None:
    if not batch_id:
        return
    batch = db.get(Batch, batch_id)
    if batch is None:
        return
    jobs = db.query(Job).filter(Job.batch_id == batch_id).all()
    completed = sum(1 for j in jobs if j.status == "completed")
    failed = sum(1 for j in jobs if j.status == "failed")
    cancelled = sum(1 for j in jobs if j.status == "cancelled")
    batch.completed_files = completed
    batch.failed_files = failed
    if batch.status == "cancelled":
        db.commit()
        return
    if completed + failed + cancelled >= len(jobs) and len(jobs) > 0:
        batch.status = "failed" if failed == len(jobs) else "completed"
    elif any(j.status == "running" for j in jobs):
        batch.status = "running"
    db.commit()


def run_inspection_job(job_id: str, settings: Settings) -> None:
    t0 = time.perf_counter()
    session_factory = get_session_factory(settings)
    with session_factory() as db:
        job = db.get(Job, job_id)
        if job is None or not job.storage_key:
            return
        if job.status == "cancelled":
            return
        if job.batch_id:
            batch = db.get(Batch, job.batch_id)
            if batch and batch.status in {"paused", "cancelled"}:
                return

        job.status = "running"
        db.commit()
        _sync_batch_status(db, job.batch_id)

        append_job_event(
            db,
            job_id,
            level="info",
            step="pipeline",
            message="MediaLens inspection pipeline started.",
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
                message="Reading C2PA Content Credentials and verifying signatures.",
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
                message="Extracting EXIF, XMP, IPTC, ICC, and PNG metadata.",
                progress=65,
            )
            meta_res = read_image_metadata(file_path, settings, job.mime)

            all_evidence: list[EvidenceItem] = [*c2pa_res.evidence, *meta_res.evidence]
            sanitized_tags = _sanitize_tags(meta_res.tags)
            if meta_res.png_chunks:
                sanitized_tags["png_text_chunks"] = meta_res.png_chunks

            frames_payload: list[dict[str, Any]] = []
            # 3 & 4. Media Engine Adapter (Image or Video) + Read-only Watermark Detection
            if job.mime.startswith("video/"):
                append_job_event(
                    db,
                    job_id,
                    level="info",
                    step="video_container",
                    message="Inspecting video container, streams, and timeline frames.",
                    progress=75,
                )
                video_res = read_video_metadata(file_path, settings)
                all_evidence.extend(video_res.evidence)
                sanitized_tags["video_container"] = video_res.container_info

                v_out = probe_video_frames(
                    path=file_path,
                    job_id=job_id,
                    container_info=video_res.container_info,
                    settings=settings,
                    max_frames=12,
                    raw_streams=video_res.raw_streams,
                    raw_format=video_res.raw_format,
                )
                wm_res = v_out.watermark
                tech_props = v_out.technical
                frames_payload = [asdict(f) for f in v_out.frames]
            else:
                append_job_event(
                    db,
                    job_id,
                    level="info",
                    step="watermark_detection",
                    message="Running read-only 3-stage NCC watermark & image technical analysis.",
                    progress=80,
                )
                wm_res, tech_props = analyze_image(file_path, job.mime)

            if wm_res.detected and wm_res.evidence is not None:
                all_evidence.append(wm_res.evidence)
                append_job_event(
                    db,
                    job_id,
                    level="warning",
                    step="watermark_detection",
                    message=(
                        f"Detected visible {wm_res.kind} in bottom-right region "
                        f"(score {wm_res.confidence:.2f}, method {wm_res.method})."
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
                "spatial_score": wm_res.spatial_score,
                "gradient_score": wm_res.gradient_score,
                "variance_score": wm_res.variance_score,
                "variant": wm_res.variant,
                "region": wm_res.region,
                "method": wm_res.method,
                "duration_ms": wm_res.duration_ms,
                "frames_sampled": wm_res.frames_sampled,
                "box": asdict(wm_res.box) if wm_res.box else None,
            }

            job.c2pa_json = json.dumps(c2pa_summary)
            job.metadata_json = json.dumps(sanitized_tags, default=str)
            job.technical_json = json.dumps(tech_props, default=str)
            job.watermark_json = json.dumps(wm_summary)
            job.frames_json = json.dumps(frames_payload)
            job.verdict = verdict_eval.verdict
            job.explanation = verdict_eval.explanation
            job.duration_ms = int((time.perf_counter() - t0) * 1000)
            job.status = "completed"
            db.commit()
            _sync_batch_status(db, job.batch_id)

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
                message=f"Analysis completed ({verdict_eval.verdict}) in {job.duration_ms} ms.",
                progress=100,
            )
        except Exception as exc:
            logger.exception("Inspection pipeline failed for job %s", job_id)
            job.status = "failed"
            job.duration_ms = int((time.perf_counter() - t0) * 1000)
            job.error_message = str(exc) or "Inspection failed."
            db.commit()
            _sync_batch_status(db, job.batch_id)
            append_job_event(
                db,
                job_id,
                level="error",
                step="error",
                message=f"Inspection failed: {job.error_message}",
                progress=100,
            )
