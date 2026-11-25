"""SQLite backups using the online backup API. Keeps the newest N files in data/backups."""

from __future__ import annotations

import asyncio
import logging
import sqlite3
from datetime import datetime
from pathlib import Path

from backend.core.settings import Settings, get_settings

logger = logging.getLogger(__name__)


def backup_now(settings: Settings | None = None, *, suffix: str = "") -> Path | None:
    """Copy the database to `backups/<name>-<stamp><suffix>.db`. `suffix` keeps a special copy
    (e.g. the one taken just before a migration) from being overwritten by a routine backup
    written in the same second."""
    settings = settings or get_settings()
    if settings.database_url and not settings.database_url.startswith("sqlite:///"):
        return None  # in-memory / non-file DB: nothing to back up
    src = settings.db_path
    if not src.exists():
        return None
    settings.backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = settings.backup_dir / f"{src.stem}-{stamp}{suffix}.db"
    with sqlite3.connect(src) as source, sqlite3.connect(dest) as target:
        source.backup(target)
    prune(settings)
    logger.info("backup written: %s", dest)
    return dest


def list_backups(settings: Settings | None = None) -> list[Path]:
    settings = settings or get_settings()
    if not settings.backup_dir.exists():
        return []
    return sorted(settings.backup_dir.glob(f"{settings.db_path.stem}-*.db"))


def prune(settings: Settings | None = None) -> int:
    settings = settings or get_settings()
    files = list_backups(settings)
    excess = files[: max(0, len(files) - settings.backup_keep)]
    for path in excess:
        path.unlink(missing_ok=True)
    return len(excess)


async def backup_loop(settings: Settings) -> None:
    """Background task: back up every `backup_interval_hours`."""
    interval = settings.backup_interval_hours * 3600
    while True:
        await asyncio.sleep(interval)
        try:
            await asyncio.to_thread(backup_now, settings)
        except Exception:
            logger.exception("scheduled backup failed")
