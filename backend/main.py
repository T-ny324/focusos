"""FastAPI application factory. Serves the API under /api and the built frontend (if present)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend import __version__
from backend.core import backup
from backend.core.clock import today_key
from backend.core.db import create_all, init_db, session_factory
from backend.core.events import bus
from backend.core.prefs import router as prefs_router
from backend.core.seed import run_seed
from backend.core.settings import REPO_ROOT, Settings, get_settings
from backend.modules.registry import load_modules

logger = logging.getLogger(__name__)


def run_migrations(settings: Settings) -> None:
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "backend" / "migrations"))
    cfg.set_main_option("sqlalchemy.url", settings.db_url)
    if _migration_pending(cfg, settings):
        # A schema change is about to run on real data: keep a copy from just before it.
        saved = backup.backup_now(settings, suffix="-pre-migration")
        logger.info("pre-migration backup: %s", saved)
    command.upgrade(cfg, "head")


def _migration_pending(cfg: Any, settings: Settings) -> bool:
    """True when the database file exists and is not at the migrations' head."""
    from alembic.runtime.migration import MigrationContext
    from alembic.script import ScriptDirectory
    from sqlalchemy import create_engine

    if not settings.db_path.exists():
        return False
    head = ScriptDirectory.from_config(cfg).get_current_head()
    engine = create_engine(settings.db_url)
    try:
        with engine.connect() as conn:
            current = MigrationContext.configure(conn).get_current_revision()
    finally:
        engine.dispose()
    return current != head


def create_app() -> FastAPI:
    settings = get_settings()
    modules = load_modules()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        init_db(settings.db_url)
        if settings.env == "test":
            create_all()
        elif settings.auto_migrate:
            run_migrations(settings)
        for spec in modules:
            if spec.register_events is not None:
                spec.register_events(bus)
        if settings.auto_seed:
            with session_factory()() as session:
                run_seed(session, modules)
        task: asyncio.Task[None] | None = None
        if settings.env != "test":
            if settings.backup_on_startup:
                await asyncio.to_thread(backup.backup_now, settings)
            task = asyncio.create_task(backup.backup_loop(settings))
        logger.info("FocusOS %s ready on http://%s:%s", __version__, settings.host, settings.port)
        try:
            yield
        finally:
            if task is not None:
                task.cancel()

    app = FastAPI(
        title="FocusOS",
        version=__version__,
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
    )

    app.include_router(prefs_router, prefix="/api/prefs", tags=["prefs"])
    for spec in modules:
        app.include_router(spec.router, prefix=f"/api/{spec.name}", tags=[spec.name])

    @app.get("/api/health", tags=["core"])
    def health() -> dict[str, Any]:
        return {
            "ok": True,
            "version": __version__,
            "day_key": today_key(),
            "env": settings.env,
            "llm_provider": settings.llm_provider,
        }

    @app.get("/api/modules", tags=["core"])
    def module_list() -> list[dict[str, Any]]:
        return [
            {"name": m.name, "milestone": m.milestone, "implemented": m.implemented}
            for m in modules
        ]

    mount_frontend(app, settings.frontend_dist)
    return app


def mount_frontend(app: FastAPI, dist: Path) -> None:
    """Serve the Vite build as a single-page app. No-op when the frontend hasn't been built."""
    index = dist / "index.html"
    if not index.exists():
        return
    assets = dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str) -> FileResponse:
        if path.startswith("api/") or path == "api":
            raise HTTPException(status_code=404)
        candidate = (dist / path).resolve()
        if path and candidate.is_file() and dist.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index)


app = create_app()
