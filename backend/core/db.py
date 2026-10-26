"""Database engine and session management. SQLite, WAL mode, foreign keys on."""

from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import DateTime, Dialect, Engine, TypeDecorator, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core.settings import get_settings


class Base(DeclarativeBase):
    pass


class UTCDateTime(TypeDecorator[datetime]):
    """Aware-UTC datetimes in and out. SQLite has no timezone column type, so without this a
    value written as aware would be read back naive and `aware - naive` would raise. Naive inputs
    are assumed to be UTC. Use this for every timestamp column instead of `DateTime`."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def _is_memory_url(url: str) -> bool:
    return url in {"sqlite://", "sqlite:///:memory:"} or ":memory:" in url


def make_engine(url: str) -> Engine:
    kwargs: dict[str, Any] = {}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if _is_memory_url(url):
            kwargs["poolclass"] = StaticPool
    engine = create_engine(url, **kwargs)
    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _set_pragmas(dbapi_conn: Any, _record: Any) -> None:
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            if not _is_memory_url(url):
                cur.execute("PRAGMA journal_mode=WAL")
            cur.close()

    return engine


def init_db(url: str | None = None) -> Engine:
    """Create (or replace) the process-wide engine. Called once at app startup and by tests."""
    global _engine, _session_factory
    settings = get_settings()
    resolved = url or settings.db_url
    if resolved.startswith("sqlite") and not _is_memory_url(resolved):
        settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    if _engine is not None:
        _engine.dispose()
    _engine = make_engine(resolved)
    _session_factory = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def get_engine() -> Engine:
    if _engine is None:
        return init_db()
    return _engine


def session_factory() -> sessionmaker[Session]:
    if _session_factory is None:
        init_db()
    assert _session_factory is not None
    return _session_factory


def get_session() -> Generator[Session, None, None]:
    """FastAPI dependency: one session per request, committed by the service layer."""
    session = session_factory()()
    try:
        yield session
    finally:
        session.close()


SessionDep = Annotated[Session, Depends(get_session)]
"""Use in routers: `def handler(session: SessionDep) -> ...`."""


def create_all() -> None:
    """Create tables directly from metadata. Tests only; the app uses Alembic migrations."""
    Base.metadata.create_all(get_engine())


def str_enum(enum_cls: type[Any], length: int = 32) -> Any:
    """SQLAlchemy Enum column that stores StrEnum *values* (not names) as plain VARCHAR."""
    from sqlalchemy import Enum as SAEnum

    return SAEnum(
        enum_cls,
        native_enum=False,
        length=length,
        values_callable=lambda e: [m.value for m in e],
        validate_strings=True,
    )
