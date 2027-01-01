from __future__ import annotations

import json
import shutil
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from clearframe.config import IMAGE_WORKERS, AppPaths
from clearframe.engines import run_engine
from clearframe.media_editor import has_active_edit_options, resolve_output_ext, run_media_edit


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


class JobManager:
    """Thread-safe SQLite job persistence + dedicated image/video worker pools."""

    def __init__(self, paths: AppPaths | None = None) -> None:
        self.paths = paths or AppPaths.resolve()
        self._db_lock = threading.Lock()
        self._cond = threading.Condition()
        self._closed = False
        self._image_executor = ThreadPoolExecutor(
            max_workers=IMAGE_WORKERS, thread_name_prefix="clearframe-img"
        )
        # Strictly 1 video job at a time.
        self._video_executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="clearframe-vid"
        )
        self._init_db()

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
                """
            )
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
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._db_lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO jobs (
                    id, filename, media_type, ext, size_bytes, sha256,
                    status, progress, options_json, input_path, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'queued', 0, ?, ?, ?)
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
                ),
            )
        self.append_event(
            job_id,
            "info",
            f"Queued {media_type} job ({filename}, {size_bytes} bytes).",
            5,
        )
        if auto_start:
            self.enqueue(job_id, media_type)
        job = self.get_job(job_id)
        assert job is not None
        return job

    def enqueue(self, job_id: str, media_type: str) -> None:
        if self._closed:
            return
        executor = self._image_executor if media_type == "image" else self._video_executor
        executor.submit(self._process_job, job_id)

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

    def list_jobs(
        self,
        search: str = "",
        status: str = "",
        media_type: str = "",
        sort_by: str = "created_at",
        sort_dir: str = "desc",
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        clauses: list[str] = []
        params: list[Any] = []
        if search.strip():
            like = f"%{search.strip()}%"
            clauses.append("(filename LIKE ? OR sha256 LIKE ?)")
            params.extend([like, like])
        if status.strip():
            clauses.append("status = ?")
            params.append(status.strip())
        if media_type.strip():
            clauses.append("media_type = ?")
            params.append(media_type.strip())

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sort_col = {
            "created_at": "created_at",
            "filename": "filename",
            "size_bytes": "size_bytes",
            "status": "status",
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
                    exit_code = NULL, error_message = NULL, finished_at = NULL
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

    def _process_job(self, job_id: str) -> None:
        with self._db_lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None or row["status"] != "queued":
                return
            conn.execute(
                "UPDATE jobs SET status = 'running', progress = 10 WHERE id = ?",
                (job_id,),
            )

        media_type = str(row["media_type"])
        ext = str(row["ext"])
        input_path = Path(row["input_path"])
        options = json.loads(row["options_json"] or "{}")
        mode = str(options.get("mode") or "watermark")
        edit_opts = dict(options.get("edit") or {}) if isinstance(options.get("edit"), dict) else {}
        if "metadata" in options and "metadata" not in edit_opts:
            edit_opts["metadata"] = options["metadata"]

        target_ext = ext
        if mode in {"edit", "watermark_and_edit"} and edit_opts:
            target_ext = resolve_output_ext(media_type, ext, edit_opts.get("output_format"))
        output_path = input_path.parent / f"output{target_ext}"
        stage_path = input_path.parent / f"cleaned_stage{ext}"

        with self._cond:
            self._cond.notify_all()

        def _on_log(level: str, message: str, progress: int | None) -> None:
            self.append_event(job_id, level, message, progress)

        try:
            if mode == "edit":
                result = run_media_edit(
                    media_type=media_type,
                    input_path=input_path,
                    output_path=output_path,
                    options=edit_opts,
                    on_log=_on_log,
                )
            elif mode == "watermark_and_edit" and has_active_edit_options(edit_opts):
                wm_res = run_engine(
                    media_type=media_type,
                    input_path=input_path,
                    output_path=stage_path,
                    options=options,
                    paths=self.paths,
                    on_log=_on_log,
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
                )
            stage_path.unlink(missing_ok=True)
            now = utc_now_iso()
            if result.status == "completed":
                with self._db_lock, self._connect() as conn:
                    conn.execute(
                        """
                        UPDATE jobs
                        SET status = 'completed', progress = 100, output_path = ?,
                            exit_code = ?, metadata_preserved = ?, finished_at = ?
                        WHERE id = ?
                        """,
                        (
                            str(output_path),
                            result.exit_code,
                            1 if result.metadata_preserved else 0,
                            now,
                            job_id,
                        ),
                    )
                self.append_event(job_id, "success", result.message, 100)
            elif result.status == "skipped":
                output_path.unlink(missing_ok=True)
                with self._db_lock, self._connect() as conn:
                    conn.execute(
                        """
                        UPDATE jobs
                        SET status = 'skipped', progress = 100, exit_code = ?,
                            error_message = ?, finished_at = ?
                        WHERE id = ?
                        """,
                        (result.exit_code, result.message, now, job_id),
                    )
                self.append_event(job_id, "warning", result.message, 100)
            else:
                output_path.unlink(missing_ok=True)
                with self._db_lock, self._connect() as conn:
                    conn.execute(
                        """
                        UPDATE jobs
                        SET status = 'failed', progress = 100, exit_code = ?,
                            error_message = ?, finished_at = ?
                        WHERE id = ?
                        """,
                        (result.exit_code, result.message, now, job_id),
                    )
                self.append_event(job_id, "error", result.message, 100)
        except Exception as exc:
            stage_path.unlink(missing_ok=True)
            output_path.unlink(missing_ok=True)
            now = utc_now_iso()
            with self._db_lock, self._connect() as conn:
                conn.execute(
                    """
                    UPDATE jobs
                    SET status = 'failed', progress = 100, error_message = ?, finished_at = ?
                    WHERE id = ?
                    """,
                    (str(exc), now, job_id),
                )
            self.append_event(job_id, "error", f"Unexpected error: {exc}", 100)

    def shutdown(self) -> None:
        self._closed = True
        with self._cond:
            self._cond.notify_all()
        self._image_executor.shutdown(wait=False, cancel_futures=False)
        self._video_executor.shutdown(wait=False, cancel_futures=False)
