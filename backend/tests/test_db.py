from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from app.core.config import Settings
from app.models.db import (
    Evidence,
    Job,
    JobEvent,
    OutputFile,
    get_engine,
    get_session_factory,
    init_db,
)


def test_database_tables_and_cascade_delete(tmp_path: Path) -> None:
    settings = Settings(
        data_dir=tmp_path,
        database_url=f"sqlite:///{tmp_path / 'schema.db'}",
    )
    init_db(settings)
    engine = get_engine(settings)
    tables = set(inspect(engine).get_table_names())
    assert {"batches", "jobs", "evidence", "events", "outputs"}.issubset(tables)

    session_factory = get_session_factory(settings)
    with session_factory() as db:
        job = Job(
            id="job-1",
            filename="sample.png",
            mime="image/png",
            size=1024,
            sha256="a" * 64,
            status="completed",
            verdict="no_markers_found",
        )
        db.add(job)
        db.add(
            Evidence(
                job_id="job-1",
                source="exif",
                field="Software",
                value="Test",
                strength="unsigned",
            )
        )
        db.add(
            JobEvent(
                job_id="job-1",
                seq=1,
                level="info",
                step="upload",
                message="Uploaded",
                progress=10,
            )
        )
        db.add(
            OutputFile(
                job_id="job-1",
                path="outputs/out.png",
                sha256="b" * 64,
                removed_tags="[]",
            )
        )
        db.commit()

        loaded = db.get(Job, "job-1")
        assert loaded is not None
        db.delete(loaded)
        db.commit()

        assert db.query(Evidence).count() == 0
        assert db.query(JobEvent).count() == 0
        assert db.query(OutputFile).count() == 0


def test_alembic_upgrade_head(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "migrated.db"
    monkeypatch.setenv("PROVLOG_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PROVLOG_DATABASE_URL", f"sqlite:///{db_path}")

    from app.core.config import get_settings

    get_settings.cache_clear()
    try:
        alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
        cfg = Config(str(alembic_ini))
        cfg.set_main_option("script_location", str(alembic_ini.parent / "alembic"))
        command.upgrade(cfg, "head")

        engine = get_engine(get_settings())
        tables = set(inspect(engine).get_table_names())
        assert {"batches", "jobs", "evidence", "events", "outputs", "alembic_version"}.issubset(
            tables
        )
    finally:
        get_settings.cache_clear()
