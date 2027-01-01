from __future__ import annotations

import secrets
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from clearframe import __app_name__, __version__
from clearframe.config import MAX_IMAGE_BYTES, MAX_VIDEO_BYTES, AppPaths
from clearframe.engines import ensure_all_engines
from clearframe.jobs import JobManager
from clearframe.routers import jobs as jobs_router
from clearframe.routers import media as media_router
from clearframe.routers import metadata as metadata_router
from clearframe.routers import system as system_router
from clearframe.routers.common import detect_media_magic, sanitize_filename

_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}

__all__ = [
    "MAX_IMAGE_BYTES",
    "MAX_VIDEO_BYTES",
    "create_app",
    "detect_media_magic",
    "ensure_all_engines",
    "sanitize_filename",
]


def _extract_host(raw_host: str | None) -> str:
    if not raw_host:
        return ""
    raw = raw_host.strip().lower()
    if raw.startswith("["):
        end = raw.find("]")
        return raw[1:end] if end != -1 else raw
    return raw.split(":", 1)[0]


def _is_local_url(raw_url: str | None) -> bool:
    if not raw_url:
        return True
    parsed = urlparse(raw_url)
    host = (parsed.hostname or "").lower()
    return host in _LOCAL_HOSTS


def create_app(paths: AppPaths | None = None) -> FastAPI:
    resolved_paths = paths or AppPaths.resolve()
    web_dir = Path(__file__).resolve().parent / "web"

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        manager = JobManager(resolved_paths)
        app.state.paths = resolved_paths
        app.state.manager = manager
        app.state.csrf_token = secrets.token_urlsafe(32)
        try:
            yield
        finally:
            manager.shutdown()

    app = FastAPI(
        title=__app_name__,
        version=__version__,
        description="Local offline-first desktop media workbench API.",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def local_only_guard(request: Request, call_next: Any) -> Response:
        host = _extract_host(request.headers.get("host"))
        if host not in _LOCAL_HOSTS:
            return JSONResponse(
                status_code=403,
                content={"error": "Forbidden host", "detail": "Local connections only."},
            )
        origin = request.headers.get("origin")
        if origin and not _is_local_url(origin):
            return JSONResponse(
                status_code=403,
                content={"error": "Forbidden origin", "detail": "Remote browser origins rejected."},
            )
        if request.method in {"POST", "PUT", "DELETE", "PATCH"}:
            sec_fetch = (request.headers.get("sec-fetch-site") or "").lower()
            if sec_fetch == "cross-site":
                return JSONResponse(
                    status_code=403,
                    content={
                        "error": "Forbidden cross-site request",
                        "detail": "Cross-site state-changing requests are rejected.",
                    },
                )
            referer = request.headers.get("referer")
            if referer and not _is_local_url(referer):
                return JSONResponse(
                    status_code=403,
                    content={"error": "Forbidden referer", "detail": "Remote referers rejected."},
                )
            csrf_hdr = request.headers.get("x-csrf-token")
            expected_csrf = getattr(request.app.state, "csrf_token", "")
            if (
                csrf_hdr is not None
                and expected_csrf
                and not secrets.compare_digest(csrf_hdr, expected_csrf)
            ):
                return JSONResponse(
                    status_code=403,
                    content={"error": "Invalid CSRF token", "detail": "CSRF validation failed."},
                )
        return await call_next(request)

    app.include_router(system_router.router)
    app.include_router(media_router.router)
    app.include_router(metadata_router.router)
    app.include_router(jobs_router.router)

    if web_dir.is_dir():
        assets_dir = web_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")
        app.mount("/static", StaticFiles(directory=str(web_dir)), name="static")

        @app.get("/", include_in_schema=False)
        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str = "") -> FileResponse:
            if full_path == "api" or full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API endpoint not found.")
            candidate = (web_dir / full_path).resolve()
            if full_path and candidate.is_relative_to(web_dir.resolve()) and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(web_dir / "index.html")

    return app
