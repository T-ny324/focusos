"""Test fixtures: isolated in-memory SQLite, test settings, clean event bus."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.core.db import create_all, init_db, session_factory
from backend.core.events import bus
from backend.core.settings import reset_settings_cache


@pytest.fixture(autouse=True)
def test_env(
    monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[None]:
    data_dir = tmp_path_factory.mktemp("data")
    monkeypatch.setenv("FOCUSOS_ENV", "test")
    monkeypatch.setenv("FOCUSOS_DATABASE_URL", "sqlite://")
    monkeypatch.setenv("FOCUSOS_DATA_DIR", str(data_dir))
    monkeypatch.setenv("FOCUSOS_AUTO_MIGRATE", "false")
    monkeypatch.setenv("FOCUSOS_LLM_PROVIDER", "none")
    monkeypatch.setenv("FOCUSOS_TIMEZONE", "Europe/London")
    monkeypatch.setenv("FOCUSOS_DAY_ROLLOVER_HOUR", "4")
    reset_settings_cache()
    bus.clear()
    init_db("sqlite://")
    create_all()
    yield
    bus.clear()
    reset_settings_cache()


@pytest.fixture
def db() -> Iterator[Session]:
    session = session_factory()()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client() -> Iterator[TestClient]:
    from backend.main import create_app

    with TestClient(create_app()) as c:
        yield c
