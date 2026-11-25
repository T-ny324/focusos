"""The `tutor_tracks` migration on a populated legacy database: rows survive, the mapping lands,
stat-source weights are split, and a data problem aborts before any DDL so the database stays
re-runnable at the previous revision."""

from __future__ import annotations

import sqlite3
from datetime import datetime, time
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import MetaData, Table, create_engine, insert
from sqlalchemy.engine import Engine

from backend.core.settings import REPO_ROOT
from backend.modules.registry import load_modules

LEGACY = "3c7d1e5a9b42"
NOW = datetime(2026, 11, 25, 10, 0)


def _config(url: str) -> Config:
    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "backend" / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def _insert(engine: Engine, table: str, **values: Any) -> int:
    """Insert a row, filling the table's other NOT NULL columns with placeholders."""
    meta = MetaData()
    tbl = Table(table, meta, autoload_with=engine)
    row = dict(values)
    for col in tbl.columns:
        if col.name in row or col.nullable or col.primary_key or col.default is not None:
            continue
        kind = type(col.type).__name__.lower()
        if "int" in kind:
            row[col.name] = 0
        elif "bool" in kind:
            row[col.name] = False
        elif "float" in kind or "double" in kind or "numeric" in kind:
            row[col.name] = 0.0
        elif "datetime" in kind:
            row[col.name] = NOW
        elif "time" in kind:
            row[col.name] = time(9, 0)
        elif "json" in kind:
            row[col.name] = []
        else:
            row[col.name] = "x"
    with engine.begin() as conn:
        res = conn.execute(insert(tbl).values(**row))
        key = res.inserted_primary_key
        assert key is not None
        return int(key[0])


def _legacy_db(tmp_path: Path, *, orphan_link: bool = False, slug_clash: bool = False) -> str:
    load_modules()
    url = f"sqlite:///{tmp_path / 'legacy.db'}"
    command.upgrade(_config(url), LEGACY)
    engine = create_engine(url)
    topics = [
        ("Prob", "Conditional/Bayes", "conditional-bayes"),
        ("Code", "Hashing", "hashing"),
        ("Code", "ML: Training loop", "ml-training-loop"),
        ("Code", "ML: CNN", "ml-cnn"),
        ("Code", "C++: Templates", "c-templates"),
        ("Stats", "Scratch: PCA via SVD", "scratch-pca-via-svd"),
        ("Fin", "Optiver OA: Orderbooks", "optiver-oa-orderbooks"),
    ]
    if slug_clash:
        # Strips to "cnn": the same slug as "CNN" inside ML frameworks → the migration must refuse.
        topics.append(("Code", "ML: cnn", "ml-cnn-2"))
    ids: dict[str, int] = {}
    for i, (area, name, slug) in enumerate(topics):
        ids[slug] = _insert(
            engine, "tutor_topics", area=area, name=name, slug=slug, sort_order=i, active=True
        )
    session_id = _insert(engine, "tutor_sessions", mode="learn", goal="g", day_key="2026-11-20")
    attempt_ids = []
    for slug in ("conditional-bayes", "hashing", "ml-cnn"):
        area = next(a for a, _, s in topics if s == slug)
        attempt_ids.append(
            _insert(
                engine,
                "tutor_attempts",
                session_id=session_id,
                topic_id=ids[slug],
                area=area,
                item=f"item {slug}",
                result="correct",
                hint_rung=0,
                target_seconds=60,
                error_tags=[],
                day_key="2026-11-20",
                interval_days=5,
                next_due="2026-11-25",
            )
        )
    for slug, level in (("conditional-bayes", 3), ("ml-cnn", 2)):
        _insert(engine, "tutor_mastery", topic_id=ids[slug], level=level)
    plan_id = _insert(engine, "plans", day_key="2026-11-25", status="draft", source="chat")
    block_a = _insert(
        engine,
        "plan_blocks",
        plan_id=plan_id,
        order=0,
        action="ML",
        kind="focus",
        status="planned",
        area="Code",
        track_key="leetcode",
        planned_minutes=60,
    )
    block_b = _insert(
        engine,
        "plan_blocks",
        plan_id=plan_id,
        order=1,
        action="Prob",
        kind="focus",
        status="planned",
        area="Prob",
        planned_minutes=30,
    )
    _insert(engine, "plan_block_topics", block_id=block_a, area="Code", topic_slug="ml-cnn")
    _insert(
        engine, "plan_block_topics", block_id=block_a, area="Code", topic_slug="ml-training-loop"
    )
    if orphan_link:
        _insert(engine, "plan_block_topics", block_id=block_b, area="Prob", topic_slug="nope")
    attr = _insert(engine, "stat_attributes", key="dsa", name="DSA", sort_order=0, active=True)
    _insert(
        engine,
        "stat_attribute_sources",
        attribute_id=attr,
        kind="tutor_area",
        ref="Code",
        exclude_prefix="ML:",
        weight=1.0,
        fallback=False,
        sort_order=0,
    )
    _insert(
        engine,
        "stat_attribute_sources",
        attribute_id=attr,
        kind="self_rating",
        weight=1.0,
        fallback=False,
        value=40.0,
        sort_order=1,
    )
    engine.dispose()
    return url


def _q(url: str, sql: str) -> list[tuple[Any, ...]]:
    with sqlite3.connect(url.removeprefix("sqlite:///")) as con:
        return con.execute(sql).fetchall()


def test_populated_legacy_database_migrates_without_losing_rows(tmp_path: Path) -> None:
    url = _legacy_db(tmp_path)
    before = {
        t: _q(url, f"SELECT count(*) FROM {t}")[0][0]
        for t in (
            "tutor_attempts",
            "tutor_sessions",
            "tutor_topics",
            "tutor_mastery",
            "plan_block_topics",
        )
    }
    command.upgrade(_config(url), "head")
    after = {t: _q(url, f"SELECT count(*) FROM {t}")[0][0] for t in before}
    assert after == before
    assert _q(url, "PRAGMA foreign_key_check") == []
    tracks = _q(url, "SELECT slug, status, sort_order FROM tutor_tracks ORDER BY sort_order")
    assert tracks == [
        ("leetcode-neetcode-150", "active", 0),
        ("ml-from-scratch-numpy", "active", 1),
        ("ml-frameworks-pytorch", "active", 2),
        ("c-prinz-prinz", "active", 3),
        ("probability-quant", "archived", 4),
        ("quant-finance", "archived", 5),
    ]
    topics = dict(
        (name, (slug, track))
        for name, slug, track in _q(
            url,
            "SELECT t.name, t.slug, tr.slug FROM tutor_topics t "
            "JOIN tutor_tracks tr ON tr.id = t.track_id",
        )
    )
    assert topics["Training loop"] == ("training-loop", "ml-frameworks-pytorch")
    assert topics["Conditional/Bayes"] == ("conditional-bayes", "probability-quant")
    assert topics["PCA via SVD"] == ("pca-via-svd", "ml-from-scratch-numpy")
    assert topics["Templates"] == ("templates", "c-prinz-prinz")
    links = _q(
        url,
        "SELECT b.action, l.topic_slug, b.learning_track FROM plan_block_topics l "
        "JOIN plan_blocks b ON b.id = l.block_id ORDER BY l.id",
    )
    assert links == [
        ("ML", "cnn", "ml-frameworks-pytorch"),
        ("ML", "training-loop", "ml-frameworks-pytorch"),
    ]
    assert _q(url, "SELECT learning_track FROM plan_blocks WHERE action = 'Prob'") == [
        ("probability-quant",)
    ]
    sources = _q(url, "SELECT kind, ref, weight FROM stat_attribute_sources ORDER BY sort_order")
    assert sources == [
        ("tutor_track", "leetcode-neetcode-150", 0.5),
        ("tutor_track", "c-prinz-prinz", 0.5),
        ("self_rating", None, 1.0),
    ]
    assert "area" not in {r[1] for r in _q(url, "PRAGMA table_info(tutor_attempts)")}
    # Round trip: the downgrade restores areas and prefixes.
    command.downgrade(_config(url), LEGACY)
    assert sorted(_q(url, "SELECT area, name FROM tutor_topics")) == sorted(
        [
            ("Prob", "Conditional/Bayes"),
            ("Code", "Hashing"),
            ("Code", "ML: Training loop"),
            ("Code", "ML: CNN"),
            ("Code", "C++: Templates"),
            ("Stats", "Scratch: PCA via SVD"),
            ("Fin", "Optiver OA: Orderbooks"),
        ]
    )
    assert _q(url, "SELECT count(*) FROM tutor_attempts")[0][0] == before["tutor_attempts"]


def test_a_data_problem_aborts_before_any_ddl_and_the_migration_can_be_re_run(
    tmp_path: Path,
) -> None:
    url = _legacy_db(tmp_path, orphan_link=True)
    with pytest.raises(RuntimeError, match="plan block topics that match no tutor topic"):
        command.upgrade(_config(url), "head")
    assert _q(url, "SELECT version_num FROM alembic_version") == [(LEGACY,)]
    assert _q(url, "SELECT name FROM sqlite_master WHERE name = 'tutor_tracks'") == []
    assert "area" in {r[1] for r in _q(url, "PRAGMA table_info(tutor_topics)")}
    with sqlite3.connect(url.removeprefix("sqlite:///")) as con:
        con.execute("DELETE FROM plan_block_topics WHERE topic_slug = 'nope'")
    command.upgrade(_config(url), "head")
    assert _q(url, "SELECT count(*) FROM tutor_tracks")[0][0] == 6


def test_a_slug_clash_after_stripping_refuses_to_guess(tmp_path: Path) -> None:
    url = _legacy_db(tmp_path, slug_clash=True)
    with pytest.raises(RuntimeError, match="would share slug 'cnn'"):
        command.upgrade(_config(url), "head")
    assert _q(url, "SELECT version_num FROM alembic_version") == [(LEGACY,)]
