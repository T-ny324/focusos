"""Migrations must reproduce the models exactly, and round-trip down and up."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, select

from backend.core.db import Base, UTCDateTime, make_engine
from backend.core.prefs import Preference
from backend.core.settings import REPO_ROOT
from backend.modules.registry import load_modules


def _config(url: str) -> Config:
    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "backend" / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def test_head_matches_models_and_round_trips(tmp_path: Path) -> None:
    load_modules()
    url = f"sqlite:///{tmp_path / 'migrate.db'}"
    cfg = _config(url)
    command.upgrade(cfg, "head")
    engine = create_engine(url)
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True, "render_as_batch": True})
        diff = compare_metadata(ctx, Base.metadata)
    assert diff == [], f"models and migrations differ: {diff}"
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    engine.dispose()


def test_utc_datetime_round_trips_aware(tmp_path: Path) -> None:
    engine = make_engine(f"sqlite:///{tmp_path / 'utc.db'}")
    Base.metadata.create_all(engine)
    from sqlalchemy.orm import Session

    stamp = datetime(2026, 10, 26, 20, 0, tzinfo=UTC)
    with Session(engine) as s:
        s.add(Preference(key="k", value=1, updated_at=stamp))
        s.commit()
    with Session(engine) as s:
        row = s.scalars(select(Preference)).one()
        assert row.updated_at == stamp
        assert row.updated_at.tzinfo is not None
    assert isinstance(Preference.__table__.c.updated_at.type, UTCDateTime)
