from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from backend.core import backup
from backend.core.settings import Settings


def _settings(tmp_path: Path, keep: int) -> Settings:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    db = data_dir / "focusos.db"
    with sqlite3.connect(db) as conn:
        conn.execute("create table t(x)")
        conn.execute("insert into t values (42)")
    return Settings(data_dir=data_dir, database_url=None, backup_keep=keep, env="test")


def test_backup_copies_db_and_prunes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    s = _settings(tmp_path, keep=2)
    paths = []
    for i in range(3):
        p = backup.backup_now(s)
        assert p is not None
        # distinct names even within the same second
        p = p.rename(p.with_name(f"focusos-2026010{i}-000000.db"))
        paths.append(p)
    backup.prune(s)
    remaining = backup.list_backups(s)
    assert len(remaining) == 2
    assert remaining[-1].name == "focusos-20260102-000000.db"
    with sqlite3.connect(remaining[-1]) as conn:
        assert conn.execute("select x from t").fetchone() == (42,)


def test_backup_skips_missing_db(tmp_path: Path) -> None:
    s = Settings(data_dir=tmp_path / "nothing", database_url=None, env="test")
    assert backup.backup_now(s) is None
