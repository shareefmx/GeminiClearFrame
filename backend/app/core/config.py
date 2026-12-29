from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PROVLOG_",
        env_file=".env",
        extra="ignore",
    )

    app_name: str = "MediaLens"
    app_subtitle: str = "Understand Your Media. Protect Your Privacy. Preserve Its Provenance."
    app_version: str = "1.0.0"

    host: str = "127.0.0.1"
    port: int = 8000

    data_dir: Path = Field(default_factory=lambda: Path(__file__).resolve().parents[2] / "data")
    database_url: str | None = None
    static_dir: Path | None = None

    max_image_size_bytes: int = 25 * 1024 * 1024
    max_video_size_bytes: int = 500 * 1024 * 1024
    retention_hours: int = 24
    subprocess_timeout_seconds: int = 30

    exiftool_bin: str = "exiftool"
    ffprobe_bin: str = "ffprobe"
    ffmpeg_bin: str = "ffmpeg"
    gwt_bin: str | None = None
    veo_bin: str | None = None

    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
        ]
    )

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def outputs_dir(self) -> Path:
        return self.data_dir / "outputs"

    @property
    def frames_dir(self) -> Path:
        return self.data_dir / "frames"

    @property
    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{(self.data_dir / 'provlog.db').resolve()}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
