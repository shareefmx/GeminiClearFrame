from __future__ import annotations

import contextlib
import json
import shutil
import sqlite3
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from clearframe.config import IMAGE_WORKERS, AppPaths, load_settings
from clearframe.engines import run_engine
from clearframe.media_editor import (
    has_active_edit_options,
    probe_media,
    resolve_output_ext,
    run_media_edit,
)
from clearframe.metadata import inspect_media_provenance


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _dir_size_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    total = 0
    for p in path.rglob("*"):
        if p.is_file():
            with contextlib.suppress(OSError):
                total += p.stat().st_size
    return total


class JobManager:
    """Thread-safe SQLite job/batch persistence + dedicated image/video worker pools."""

    def __init__(self, paths: AppPaths | None = None) -> None:
        self.paths = paths or AppPaths.resolve()
        self._db_lock = threading.Lock()
        self._runtime_lock = threading.Lock()
        self._cond = threading.Condition()
        self._closed = False
        self._paused = False
        self._cancel_events: dict[str, threading.Event] = {}
        self._active_procs: dict[str, subprocess.Popen[Any]] = {}
        self._in_flight: set[str] = set()

        settings = load_settings(self.paths)
        app_cfg = settings.get("app") if isinstance(settings.get("app"), dict) else {}
        raw_workers = app_cfg.get("image_concurrency", IMAGE_WORKERS) if app_cfg else IMAGE_WORKERS
        try:
            img_workers = max(1, min(4, int(raw_workers)))
        except (TypeError, ValueError):
            img_workers = IMAGE_WORKERS

        self._image_executor = ThreadPoolExecutor(
            max_workers=img_workers, thread_name_prefix="clearframe-img"
        )
        # Strictly 1 video job at a time to protect CPU/RAM/disk I/O.
        self._video_executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="clearframe-vid"
        )
        self._init_db()
        self._cleanup_orphaned_temp_files()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.paths.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        return conn

    def _init_db(self) -> None:
        with self._db_lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    media_type TEXT NOT NULL,
                    ext TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    sha256 TEXT NOT NULL,
                    status TEXT NOT NULL,
                    progress INTEGER NOT NULL DEFAULT 0,
                    options_json TEXT NOT NULL,
                    input_path TEXT NOT NULL,
                    output_path TEXT,
                    exit_code INTEGER,
                    metadata_preserved INTEGER NOT NULL DEFAULT 0,
                    error_message TEXT,
                    created_at TEXT NOT NULL,
                    finished_at TEXT
                );
                CREATE INDEX IF NOT EXISTS ix_jobs_created ON jobs (created_at DESC);
                CREATE INDEX IF NOT EXISTS ix_jobs_status ON jobs (status);

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
                    seq INTEGER NOT NULL,
                    level TEXT NOT NULL,
                    message TEXT NOT NULL,
                    progress INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                CREATE UNIQUE INDEX IF NOT EXISTS ix_events_job_seq ON events (job_id, seq);

                CREATE TABLE IF NOT EXISTS batches (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    total_count INTEGER NOT NULL DEFAULT 0,
                    options_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS staged_media (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    media_type TEXT NOT NULL,
                    ext TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    sha256 TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    info_json TEXT,
                    metadata_json TEXT,
                    provenance_json TEXT,
                    created_at TEXT NOT NULL
                );
                """
            )

            # Safe idempotent column migrations for existing databases
            existing_cols = {
                str(r["name"]) for r in conn.execute("PRAGMA table_info(jobs)").fetchall()
            }
            migrations = {
                "batch_id": "TEXT",
                "mode": "TEXT NOT NULL DEFAULT 'watermark'",
                "input_info_json": "TEXT",
                "output_info_json": "TEXT",
                "output_size_bytes": "INTEGER",
                "duration_ms": "INTEGER",
                "original_metadata_json": "TEXT",
                "provenance_summary_json": "TEXT",
                "detection_evidence_json": "TEXT",
                "started_at": "TEXT",
            }
            for col_name, col_def in migrations.items():
                if col_name not in existing_cols:
                    conn.execute(f"ALTER TABLE jobs ADD COLUMN {col_name} {col_def}")
            conn.execute("CREATE INDEX IF NOT EXISTS ix_jobs_batch ON jobs (batch_id)")
            conn.execute("PRAGMA user_version = 2")

            stale_rows = conn.execute(
                "SELECT id FROM jobs WHERE status IN ('queued', 'running')"
            ).fetchall()
            if stale_rows:
                now = utc_now_iso()
                msg = "Interrupted by server shutdown. Click Retry to run again."
                for srow in stale_rows:
                    jid = str(srow["id"])
                    conn.execute(
                        """
                        UPDATE jobs
                        SET status = 'failed', progress = 100, error_message = ?, finished_at = ?
                        WHERE id = ?
                        """,
                        (msg, now, jid),
                    )
                    seq_row = conn.execute(
                        "SELECT COALESCE(MAX(seq), 0) AS max_seq FROM events WHERE job_id = ?",
                        (jid,),
                    ).fetchone()
                    next_seq = int(seq_row["max_seq"]) + 1 if seq_row else 1
                    conn.execute(
                        """
                        INSERT INTO events (job_id, seq, level, message, progress, created_at)
                        VALUES (?, ?, 'error', ?, 100, ?)
                        """,
                        (jid, next_seq, msg, now),
                    )

    def _cleanup_orphaned_temp_files(self) -> int:
        removed = 0
        prefixes = ("stage_", "fallback_", "cleaned_stage", ".fallback_", ".")
        for folder in (self.paths.jobs_dir, self.paths.staged_dir):
            if not folder.exists():
                continue
            for p in folder.rglob("*"):
                if not p.is_file():
                    continue
                if (
                    p.name == "upload.tmp"
                    or p.name.endswith(".tmp")
                    or p.name.startswith(prefixes[:4])
                ):
                    try:
                        p.unlink(missing_ok=True)
                        removed += 1
                    except OSError:
                        pass
        return removed

    def cleanup_temp_files(self, clear_staged: bool = True) -> dict[str, int]:
        """Remove temporary staging artifacts safely without touching saved job outputs."""
        removed = self._cleanup_orphaned_temp_files()
        staged_removed = 0
        if clear_staged:
            with self._db_lock, self._connect() as conn:
                rows = conn.execute("SELECT id, file_path FROM staged_media").fetchall()
                for r in rows:
                    fp = Path(r["file_path"])
                    if fp.parent.is_dir() and fp.parent.parent == self.paths.staged_dir:
                        shutil.rmtree(fp.parent, ignore_errors=True)
                        staged_removed += 1
                conn.execute("DELETE FROM staged_media")
        return {"temp_files_removed": removed, "staged_items_removed": staged_removed}

    def stage_media(
        self,
        *,
        media_id: str,
        filename: str,
        media_type: str,
        ext: str,
        size_bytes: int,
        sha256: str,
        file_path: Path,
        info: dict[str, Any],
        provenance: dict[str, Any],
    ) -> dict[str, Any]:
        now = utc_now_iso()
        meta_json = json.dumps(provenance.get("all_tags") or {})
        prov_summary = {
            "c2pa": provenance.get("c2pa"),
            "privacy_summary": provenance.get("privacy_summary"),
            "visible_detection": provenance.get("visible_detection"),
            "evidence": provenance.get("evidence"),
            "disclaimers": provenance.get("disclaimers"),
        }
        with self._db_lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO staged_media (
                    id, filename, media_type, ext, size_bytes, sha256,
                    file_path, info_json, metadata_json, provenance_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    media_id,
                    filename,
                    media_type,
                    ext,
                    size_bytes,
                    sha256,
                    str(file_path),
                    json.dumps(info),
                    meta_json,
                    json.dumps(prov_summary),
                    now,
                ),
            )
        return {
            "media_id": media_id,
            "filename": filename,
            "media_type": media_type,
            "ext": ext,
            "size_bytes": size_bytes,
            "sha256": sha256,
            "info": info,
            "provenance": provenance,
            "created_at": now,
        }

    def get_staged_media(self, media_id: str) -> dict[str, Any] | None:
        with self._db_lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM staged_media WHERE id = ?", (media_id,)).fetchone()
        if row is None:
            return None
        return {
            "media_id": str(row["id"]),
            "filename": str(row["filename"]),
            "media_type": str(row["media_type"]),
            "ext": str(row["ext"]),
            "size_bytes": int(row["size_bytes"]),
            "sha256": str(row["sha256"]),
            "file_path": Path(row["file_path"]),
            "info": json.loads(row["info_json"] or "{}"),
            "metadata": json.loads(row["metadata_json"] or "{}"),
            "provenance": json.loads(row["provenance_json"] or "{}"),
            "created_at": str(row["created_at"]),
        }

    def create_batch(
        self, batch_id: str, name: str, total_count: int, options: dict[str, Any]
    ) -> None:
        now = utc_now_iso()
        with self._db_lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO batches (id, name, total_count, options_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (batch_id, name, total_count, json.dumps(options), now),
            )

    def create_job(
        self,
        job_id: str,
        filename: str,
        media_type: str,
        ext: str,
        size_bytes: int,
        sha256: str,
        options: dict[str, Any],
        input_path: Path,
        auto_start: bool = True,
        batch_id: str | None = None,
        input_info: dict[str, Any] | None = None,
        original_metadata: dict[str, Any] | None = None,
        provenance_summary: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        mode = str(options.get("mode") or "watermark")
        resolved_info = (
            input_info if input_info is not None else probe_media(input_path, media_type)
        )

        if provenance_summary is None and input_path.is_file() and size_bytes > 16:
            try:
                prov = inspect_media_provenance(input_path, media_type, include_visible_scan=False)
                original_metadata = original_metadata or prov.get("all_tags") or {}
                provenance_summary = {
                    "c2pa": prov.get("c2pa"),
                    "privacy_summary": prov.get("privacy_summary"),
                }
            except Exception:
                provenance_summary = {}

        with self._db_lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO jobs (
                    id, filename, media_type, ext, size_bytes, sha256,
                    status, progress, options_json, input_path, created_at,
                    batch_id, mode, input_info_json, original_metadata_json,
                    provenance_summary_json
                ) VALUES (?, ?, ?, ?, ?, ?, 'queued', 0, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    filename,
                    media_type,
                    ext,
                    size_bytes,
                    sha256,
                    json.dumps(options),
                    str(input_path),
                    now,
                    batch_id,
                    mode,
                    json.dumps(resolved_info or {}),
                    json.dumps(original_metadata or {}),
                    json.dumps(provenance_summary or {}),
                ),
            )
        self.append_event(
            job_id,
            "info",
            f"Queued {media_type} job ({filename}, {size_bytes} bytes).",
            5,
        )
        if auto_start and not self._paused:
            self.enqueue(job_id, media_type)
        job = self.get_job(job_id)
        assert job is not None
        return job

    def enqueue(self, job_id: str, media_type: str) -> None:
        if self._closed or self._paused:
            return
        with self._runtime_lock:
            self._cancel_events.setdefault(job_id, threading.Event()).clear()
        executor = self._image_executor if media_type == "image" else self._video_executor
        executor.submit(self._process_job, job_id)

    def pause_queue(self) -> dict[str, Any]:
        self._paused = True
        return {"paused": True}

    def resume_queue(self) -> dict[str, Any]:
        self._paused = False
        with self._db_lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, media_type FROM jobs WHERE status = 'queued' ORDER BY created_at ASC"
            ).fetchall()
        resumed = 0
        for row in rows:
            jid = str(row["id"])
            with self._runtime_lock:
                if jid in self._in_flight:
                    continue
            self.enqueue(jid, str(row["media_type"]))
            resumed += 1
        return {"paused": False, "resumed_jobs": resumed}

    def is_queue_paused(self) -> bool:
        return self._paused

    def cancel_job(self, job_id: str) -> dict[str, Any] | None:
        with self._db_lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None:
                return None
            status = str(row["status"])
            if status in {"completed", "skipped", "failed", "cancelled"}:
                return self._row_to_dict(row)

        with self._runtime_lock:
            ev = self._cancel_events.setdefault(job_id, threading.Event())
            ev.set()
            proc = self._active_procs.get(job_id)

        if proc is not None:
            try:
                proc.terminate()
                try:
                    proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
            except OSError:
                pass

        now = utc_now_iso()
        with self._db_lock, self._connect() as conn:
            cur = conn.execute("SELECT status FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if cur and cur["status"] == "queued":
                conn.execute(
                    """
                    UPDATE jobs
                    SET status = 'cancelled', progress = 100,
                        error_message = 'Cancelled by user.', finished_at = ?
                    WHERE id = ?
                    """,
                    (now, job_id),
                )
        if status == "queued":
            self.append_event(job_id, "warning", "Job cancelled before execution.", 100)
        else:
            self.append_event(job_id, "warning", "Cancellation requested; stopping worker...", None)
        return self.get_job(job_id)

    def append_event(
        self,
        job_id: str,
        level: str,
        message: str,
        progress: int | None = None,
    ) -> dict[str, Any] | None:
        now = utc_now_iso()
        with self._db_lock, self._connect() as conn:
            row = conn.execute("SELECT progress FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None:
                return None
            eff_progress = int(row["progress"]) if progress is None else int(progress)
            seq_row = conn.execute(
                "SELECT COALESCE(MAX(seq), 0) AS max_seq FROM events WHERE job_id = ?",
                (job_id,),
            ).fetchone()
            seq = int(seq_row["max_seq"]) + 1 if seq_row else 1
            conn.execute(
                """
                INSERT INTO events (job_id, seq, level, message, progress, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (job_id, seq, level, message, eff_progress, now),
            )
            if progress is not None:
                conn.execute(
                    "UPDATE jobs SET progress = ? WHERE id = ?",
                    (eff_progress, job_id),
                )
        ev = {
            "seq": seq,
            "level": level,
            "message": message,
            "progress": eff_progress,
            "created_at": now,
        }
        with self._cond:
            self._cond.notify_all()
        return ev

    def _has_events_since(self, job_id: str, since_seq: int) -> bool:
        with self._db_lock, self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM events WHERE job_id = ? AND seq > ? LIMIT 1",
                (job_id, since_seq),
            ).fetchone()
        return row is not None

    def wait_for_events(self, job_id: str, since_seq: int, timeout: float = 0.5) -> None:
        with self._cond:
            if not self._has_events_since(job_id, since_seq):
                self._cond.wait(timeout=timeout)

    def list_events(self, job_id: str, since_seq: int = 0) -> list[dict[str, Any]]:
        with self._db_lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT seq, level, message, progress, created_at
                FROM events
                WHERE job_id = ? AND seq > ?
                ORDER BY seq ASC
                """,
                (job_id, since_seq),
            ).fetchall()
        return [dict(r) for r in rows]

    def _row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["options"] = json.loads(item.pop("options_json") or "{}")
        item["input_info"] = json.loads(item.pop("input_info_json", None) or "{}")
        item["output_info"] = json.loads(item.pop("output_info_json", None) or "{}")
        item["original_metadata"] = json.loads(item.pop("original_metadata_json", None) or "{}")
        item["provenance_summary"] = json.loads(item.pop("provenance_summary_json", None) or "{}")
        item["detection_evidence"] = json.loads(item.pop("detection_evidence_json", None) or "{}")
        item["metadata_preserved"] = bool(item.get("metadata_preserved"))
        out_path = item.get("output_path")
        item["has_output"] = bool(out_path and Path(out_path).is_file())
        # Never expose raw server filesystem paths to API clients.
        item.pop("input_path", None)
        item.pop("output_path", None)
        return item

    def get_job(self, job_id: str, include_events: bool = True) -> dict[str, Any] | None:
        with self._db_lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None:
                return None
            data = self._row_to_dict(row)
        if include_events:
            data["events"] = self.list_events(job_id, 0)
        return data

    def get_job_paths(self, job_id: str) -> tuple[str, Path, Path | None, str] | None:
        """Internal-only helper returning (filename, input_path, output_path, media_type)."""
        with self._db_lock, self._connect() as conn:
            row = conn.execute(
                "SELECT filename, input_path, output_path, media_type FROM jobs WHERE id = ?",
                (job_id,),
            ).fetchone()
        if row is None:
            return None
        in_p = Path(row["input_path"])
        out_p = Path(row["output_path"]) if row["output_path"] else None
        return str(row["filename"]), in_p, out_p, str(row["media_type"])

    def get_dashboard_stats(self) -> dict[str, Any]:
        with self._db_lock, self._connect() as conn:
            status_rows = conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM jobs GROUP BY status"
            ).fetchall()
            type_rows = conn.execute(
                "SELECT media_type, COUNT(*) AS cnt FROM jobs GROUP BY media_type"
            ).fetchall()
            batch_row = conn.execute("SELECT COUNT(*) AS cnt FROM batches").fetchone()

        counts = {r["status"]: int(r["cnt"]) for r in status_rows}
        types = {r["media_type"]: int(r["cnt"]) for r in type_rows}
        succeeded = counts.get("completed", 0)
        skipped = counts.get("skipped", 0)
        failed = counts.get("failed", 0)
        cancelled = counts.get("cancelled", 0)
        queued = counts.get("queued", 0)
        running = counts.get("running", 0)
        return {
            "total": sum(counts.values()),
            "processed": succeeded + skipped + failed + cancelled,
            "succeeded": succeeded,
            "skipped": skipped,
            "failed": failed,
            "cancelled": cancelled,
            "queued": queued,
            "running": running,
            "active": queued + running,
            "images_count": types.get("image", 0),
            "videos_count": types.get("video", 0),
            "batches_count": int(batch_row["cnt"]) if batch_row else 0,
            "storage_bytes": _dir_size_bytes(self.paths.jobs_dir)
            + _dir_size_bytes(self.paths.staged_dir),
            "queue_paused": self._paused,
        }

    def list_jobs(
        self,
        search: str = "",
        status: str = "",
        media_type: str = "",
        batch_id: str = "",
        sort_by: str = "created_at",
        sort_dir: str = "desc",
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        clauses: list[str] = []
        params: list[Any] = []
        if search.strip():
            like = f"%{search.strip()}%"
            clauses.append("(filename LIKE ? OR sha256 LIKE ? OR mode LIKE ?)")
            params.extend([like, like, like])
        if status.strip():
            clauses.append("status = ?")
            params.append(status.strip())
        if media_type.strip():
            clauses.append("media_type = ?")
            params.append(media_type.strip())
        if batch_id.strip():
            clauses.append("batch_id = ?")
            params.append(batch_id.strip())

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sort_col = {
            "created_at": "created_at",
            "filename": "filename",
            "size_bytes": "size_bytes",
            "status": "status",
            "duration_ms": "duration_ms",
        }.get(sort_by, "created_at")
        direction = "ASC" if sort_dir.lower() == "asc" else "DESC"

        offset = max(0, (page - 1) * page_size)
        with self._db_lock, self._connect() as conn:
            total_row = conn.execute(
                f"SELECT COUNT(*) FROM jobs {where_sql}",  # noqa: S608
                params,
            ).fetchone()
            total = int(total_row[0]) if total_row else 0
            rows = conn.execute(
                f"""
                SELECT * FROM jobs
                {where_sql}
                ORDER BY {sort_col} {direction}, created_at DESC
                LIMIT ? OFFSET ?
                """,  # noqa: S608
                [*params, page_size, offset],
            ).fetchall()

            stat_rows = conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM jobs GROUP BY status"
            ).fetchall()

        counts = {r["status"]: int(r["cnt"]) for r in stat_rows}
        succeeded = counts.get("completed", 0)
        skipped = counts.get("skipped", 0)
        failed = counts.get("failed", 0)
        queued = counts.get("queued", 0)
        running = counts.get("running", 0)
        stats = {
            "processed": succeeded + skipped + failed,
            "succeeded": succeeded,
            "skipped": skipped,
            "failed": failed,
            "active": queued + running,
            "total": sum(counts.values()),
        }
        return {
            "items": [self._row_to_dict(r) for r in rows],
            "total": total,
            "page": page,
            "page_size": page_size,
            "stats": stats,
        }

    def list_batches(self, page: int = 1, page_size: int = 20) -> dict[str, Any]:
        offset = max(0, (page - 1) * page_size)
        with self._db_lock, self._connect() as conn:
            total_row = conn.execute("SELECT COUNT(*) FROM batches").fetchone()
            total = int(total_row[0]) if total_row else 0
            b_rows = conn.execute(
                "SELECT * FROM batches ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (page_size, offset),
            ).fetchall()
            batches: list[dict[str, Any]] = []
            for b in b_rows:
                bid = str(b["id"])
                j_rows = conn.execute(
                    "SELECT * FROM jobs WHERE batch_id = ? ORDER BY created_at ASC",
                    (bid,),
                ).fetchall()
                items = [self._row_to_dict(jr) for jr in j_rows]
                avg_prog = (
                    round(sum(int(it.get("progress") or 0) for it in items) / len(items))
                    if items
                    else 0
                )
                batches.append(
                    {
                        "id": bid,
                        "name": str(b["name"]),
                        "total_count": len(items) or int(b["total_count"]),
                        "created_at": str(b["created_at"]),
                        "overall_progress": avg_prog,
                        "completed": sum(1 for it in items if it["status"] == "completed"),
                        "failed": sum(1 for it in items if it["status"] == "failed"),
                        "skipped": sum(1 for it in items if it["status"] == "skipped"),
                        "cancelled": sum(1 for it in items if it["status"] == "cancelled"),
                        "active": sum(1 for it in items if it["status"] in {"queued", "running"}),
                        "jobs": items,
                    }
                )
        return {"items": batches, "total": total, "page": page, "page_size": page_size}

    def get_batch(self, batch_id: str) -> dict[str, Any] | None:
        with self._db_lock, self._connect() as conn:
            b = conn.execute("SELECT * FROM batches WHERE id = ?", (batch_id,)).fetchone()
            if b is None:
                return None
            j_rows = conn.execute(
                "SELECT * FROM jobs WHERE batch_id = ? ORDER BY created_at ASC",
                (batch_id,),
            ).fetchall()
        items = [self._row_to_dict(jr) for jr in j_rows]
        avg_prog = (
            round(sum(int(it.get("progress") or 0) for it in items) / len(items)) if items else 0
        )
        return {
            "id": str(b["id"]),
            "name": str(b["name"]),
            "total_count": len(items) or int(b["total_count"]),
            "created_at": str(b["created_at"]),
            "overall_progress": avg_prog,
            "completed": sum(1 for it in items if it["status"] == "completed"),
            "failed": sum(1 for it in items if it["status"] == "failed"),
            "skipped": sum(1 for it in items if it["status"] == "skipped"),
            "cancelled": sum(1 for it in items if it["status"] == "cancelled"),
            "active": sum(1 for it in items if it["status"] in {"queued", "running"}),
            "jobs": items,
        }

    def cancel_batch(self, batch_id: str) -> dict[str, Any] | None:
        batch = self.get_batch(batch_id)
        if batch is None:
            return None
        for job in batch["jobs"]:
            if job["status"] in {"queued", "running"}:
                self.cancel_job(job["id"])
        return self.get_batch(batch_id)

    def retry_batch_failed(self, batch_id: str) -> dict[str, Any] | None:
        batch = self.get_batch(batch_id)
        if batch is None:
            return None
        for job in batch["jobs"]:
            if job["status"] in {"failed", "skipped", "cancelled"}:
                self.retry_job(job["id"])
        return self.get_batch(batch_id)

    def retry_job(self, job_id: str) -> dict[str, Any] | None:
        with self._db_lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None:
                return None
            if row["status"] in {"queued", "running"}:
                return self._row_to_dict(row)
            old_out = row["output_path"]
            if old_out and Path(old_out).is_file():
                Path(old_out).unlink(missing_ok=True)
            conn.execute(
                """
                UPDATE jobs
                SET status = 'queued', progress = 0, output_path = NULL,
                    output_info_json = NULL, output_size_bytes = NULL,
                    duration_ms = NULL, detection_evidence_json = NULL,
                    exit_code = NULL, error_message = NULL,
                    started_at = NULL, finished_at = NULL
                WHERE id = ?
                """,
                (job_id,),
            )
            media_type = str(row["media_type"])
            filename = str(row["filename"])
        self.append_event(job_id, "info", f"Retrying job for {filename}.", 5)
        self.enqueue(job_id, media_type)
        return self.get_job(job_id)

    def delete_job(self, job_id: str) -> bool:
        with self._runtime_lock:
            ev = self._cancel_events.get(job_id)
            if ev:
                ev.set()
            proc = self._active_procs.get(job_id)
        if proc is not None:
            with contextlib.suppress(OSError):
                proc.terminate()

        with self._db_lock, self._connect() as conn:
            row = conn.execute("SELECT id FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None:
                return False
            conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
        job_folder = self.paths.jobs_dir / job_id
        if job_folder.exists():
            shutil.rmtree(job_folder, ignore_errors=True)
        with self._cond:
            self._cond.notify_all()
        return True

    def _copy_to_user_export_folder(self, output_path: Path, filename: str, job_id: str) -> None:
        settings = load_settings(self.paths)
        app_cfg = settings.get("app") if isinstance(settings.get("app"), dict) else {}
        folder_str = str(app_cfg.get("output_folder") or "").strip() if app_cfg else ""
        if not folder_str:
            return
        dest_dir = Path(folder_str).expanduser()
        if not dest_dir.is_absolute():
            return
        try:
            dest_dir.mkdir(parents=True, exist_ok=True)
            stem = Path(filename).stem
            target = dest_dir / f"geminiclearframe_{stem}_{job_id[:8]}{output_path.suffix}"
            tmp = target.with_suffix(f".copy{output_path.suffix}")
            shutil.copy2(output_path, tmp)
            tmp.replace(target)
        except OSError:
            pass

    def _process_job(self, job_id: str) -> None:
        if self._closed or self._paused:
            return
        with self._runtime_lock:
            if job_id in self._in_flight:
                return
            self._in_flight.add(job_id)
            cancel_ev = self._cancel_events.setdefault(job_id, threading.Event())

        t_start = time.monotonic()
        started_iso = utc_now_iso()
        try:
            with self._db_lock, self._connect() as conn:
                row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
                if row is None or row["status"] != "queued":
                    return
                if cancel_ev.is_set():
                    conn.execute(
                        """
                        UPDATE jobs
                        SET status = 'cancelled', progress = 100,
                            error_message = 'Cancelled by user.', finished_at = ?
                        WHERE id = ?
                        """,
                        (utc_now_iso(), job_id),
                    )
                    return
                conn.execute(
                    "UPDATE jobs SET status = 'running', progress = 10, "
                    "started_at = ? WHERE id = ?",
                    (started_iso, job_id),
                )

            media_type = str(row["media_type"])
            ext = str(row["ext"])
            filename = str(row["filename"])
            input_path = Path(row["input_path"])
            options = json.loads(row["options_json"] or "{}")
            mode = str(options.get("mode") or "watermark")
            edit_opts = (
                dict(options.get("edit") or {}) if isinstance(options.get("edit"), dict) else {}
            )
            if "metadata" in options and "metadata" not in edit_opts:
                edit_opts["metadata"] = options["metadata"]
            if "privacy" in options and "privacy" not in edit_opts:
                edit_opts["privacy"] = options["privacy"]

            target_ext = ext
            if mode in {"edit", "watermark_and_edit"} and edit_opts:
                target_ext = resolve_output_ext(media_type, ext, edit_opts.get("output_format"))
            output_path = input_path.parent / f"output{target_ext}"
            stage_path = input_path.parent / f"cleaned_stage{ext}"

            with self._cond:
                self._cond.notify_all()

            def _on_log(level: str, message: str, progress: int | None) -> None:
                self.append_event(job_id, level, message, progress)

            def _on_process(proc: subprocess.Popen[Any] | None) -> None:
                with self._runtime_lock:
                    if proc is None:
                        self._active_procs.pop(job_id, None)
                    else:
                        self._active_procs[job_id] = proc

            try:
                if mode == "edit":
                    result = run_media_edit(
                        media_type=media_type,
                        input_path=input_path,
                        output_path=output_path,
                        options=edit_opts,
                        on_log=_on_log,
                        cancel_event=cancel_ev,
                        on_process=_on_process,
                    )
                elif mode == "watermark_and_edit" and has_active_edit_options(edit_opts):
                    wm_res = run_engine(
                        media_type=media_type,
                        input_path=input_path,
                        output_path=stage_path,
                        options=options,
                        paths=self.paths,
                        on_log=_on_log,
                        cancel_event=cancel_ev,
                        on_process=_on_process,
                    )
                    if wm_res.status == "completed" and stage_path.is_file():
                        self.append_event(
                            job_id, "info", "Applying post-clean editing & enhancement...", 55
                        )
                        result = run_media_edit(
                            media_type=media_type,
                            input_path=stage_path,
                            output_path=output_path,
                            options=edit_opts,
                            on_log=_on_log,
                            cancel_event=cancel_ev,
                            on_process=_on_process,
                        )
                        if result.status == "completed" and wm_res.evidence:
                            result = type(result)(
                                status=result.status,
                                exit_code=result.exit_code,
                                message=result.message,
                                metadata_preserved=result.metadata_preserved
                                or wm_res.metadata_preserved,
                                evidence=wm_res.evidence,
                            )
                    else:
                        result = wm_res
                else:
                    result = run_engine(
                        media_type=media_type,
                        input_path=input_path,
                        output_path=output_path,
                        options=options,
                        paths=self.paths,
                        on_log=_on_log,
                        cancel_event=cancel_ev,
                        on_process=_on_process,
                    )

                stage_path.unlink(missing_ok=True)
                now = utc_now_iso()
                duration_ms = max(1, int(round((time.monotonic() - t_start) * 1000)))
                ev_json = json.dumps(result.evidence or {})

                if result.status == "completed":
                    out_info = probe_media(output_path, media_type)
                    out_size = output_path.stat().st_size if output_path.is_file() else None
                    self._copy_to_user_export_folder(output_path, filename, job_id)
                    with self._db_lock, self._connect() as conn:
                        conn.execute(
                            """
                            UPDATE jobs
                            SET status = 'completed', progress = 100, output_path = ?,
                                output_info_json = ?, output_size_bytes = ?, duration_ms = ?,
                                detection_evidence_json = ?,
                                exit_code = ?, metadata_preserved = ?, finished_at = ?
                            WHERE id = ?
                            """,
                            (
                                str(output_path),
                                json.dumps(out_info),
                                out_size,
                                duration_ms,
                                ev_json,
                                result.exit_code,
                                1 if result.metadata_preserved else 0,
                                now,
                                job_id,
                            ),
                        )
                    self.append_event(job_id, "success", result.message, 100)
                elif result.status == "cancelled":
                    output_path.unlink(missing_ok=True)
                    with self._db_lock, self._connect() as conn:
                        conn.execute(
                            """
                            UPDATE jobs
                            SET status = 'cancelled', progress = 100, duration_ms = ?,
                                exit_code = ?, error_message = ?, finished_at = ?
                            WHERE id = ?
                            """,
                            (duration_ms, result.exit_code, result.message, now, job_id),
                        )
                    self.append_event(job_id, "warning", result.message, 100)
                elif result.status == "skipped":
                    output_path.unlink(missing_ok=True)
                    with self._db_lock, self._connect() as conn:
                        conn.execute(
                            """
                            UPDATE jobs
                            SET status = 'skipped', progress = 100, duration_ms = ?,
                                detection_evidence_json = ?,
                                exit_code = ?, error_message = ?, finished_at = ?
                            WHERE id = ?
                            """,
                            (duration_ms, ev_json, result.exit_code, result.message, now, job_id),
                        )
                    self.append_event(job_id, "warning", result.message, 100)
                else:
                    output_path.unlink(missing_ok=True)
                    with self._db_lock, self._connect() as conn:
                        conn.execute(
                            """
                            UPDATE jobs
                            SET status = 'failed', progress = 100, duration_ms = ?,
                                detection_evidence_json = ?,
                                exit_code = ?, error_message = ?, finished_at = ?
                            WHERE id = ?
                            """,
                            (duration_ms, ev_json, result.exit_code, result.message, now, job_id),
                        )
                    self.append_event(job_id, "error", result.message, 100)
            except Exception as exc:
                stage_path.unlink(missing_ok=True)
                output_path.unlink(missing_ok=True)
                now = utc_now_iso()
                duration_ms = max(1, int(round((time.monotonic() - t_start) * 1000)))
                with self._db_lock, self._connect() as conn:
                    conn.execute(
                        """
                        UPDATE jobs
                        SET status = 'failed', progress = 100, duration_ms = ?,
                            error_message = ?, finished_at = ?
                        WHERE id = ?
                        """,
                        (duration_ms, str(exc), now, job_id),
                    )
                self.append_event(job_id, "error", f"Unexpected error: {exc}", 100)
        finally:
            with self._runtime_lock:
                self._in_flight.discard(job_id)
                self._active_procs.pop(job_id, None)
                self._cancel_events.pop(job_id, None)

    def shutdown(self) -> None:
        self._closed = True
        with self._runtime_lock:
            for ev in self._cancel_events.values():
                ev.set()
            for proc in list(self._active_procs.values()):
                with contextlib.suppress(OSError):
                    proc.terminate()
        with self._cond:
            self._cond.notify_all()
        self._image_executor.shutdown(wait=False, cancel_futures=False)
        self._video_executor.shutdown(wait=False, cancel_futures=False)
