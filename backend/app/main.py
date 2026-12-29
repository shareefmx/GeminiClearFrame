from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.batches import router as batches_router
from app.api.health import router as health_router
from app.api.history import router as history_router
from app.api.inspect import router as inspect_router
from app.api.jobs import router as jobs_router
from app.api.logs import router as logs_router
from app.core.config import get_settings
from app.core.errors import AppError, register_exception_handlers
from app.core.logging import configure_logging
from app.models.db import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    settings = get_settings()
    configure_logging()
    init_db(settings)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    app.include_router(health_router, prefix="/api")
    app.include_router(history_router, prefix="/api")
    app.include_router(inspect_router, prefix="/api")
    app.include_router(jobs_router, prefix="/api")
    app.include_router(batches_router, prefix="/api")
    app.include_router(logs_router, prefix="/api")

    if settings.static_dir and settings.static_dir.exists():
        static_root = settings.static_dir.resolve()
        assets_dir = static_root / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def spa_fallback(full_path: str) -> FileResponse:
            if full_path == "api" or full_path.startswith("api/"):
                raise AppError(
                    code="HTTP_404",
                    message="Not Found",
                    hint="Verify the API route and retry.",
                    status_code=404,
                )
            candidate = (static_root / full_path).resolve()
            if full_path and candidate.is_relative_to(static_root) and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(Path(static_root / "index.html"))

    return app


app = create_app()
