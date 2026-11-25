"""learning tracks

Tutor topics used to live in four fixed areas (Prob, Stats, Fin, Code), with groups inside an area
told apart by a name prefix ("ML: Training loop"). This migration makes tracks a first-class,
editable entity (`tutor_tracks`: name, slug, description, status, weight, target_level, …), hangs
every topic on exactly one track, strips the prefixes, and re-points everything that referred to
areas: attempts (through their topic), planner links (now by opaque topic id), plan blocks
(`area` → `learning_track`) and stats sources (`tutor_area` → one `tutor_track` source per track
that now holds the topics the old source matched, the old weight split evenly across them). Stat
snapshots gain an overall figure and a per-track table; old snapshots keep their values and simply
have no track rows.

Every data check runs before the first DDL statement, so a problem (a slug clash after stripping a
prefix, a planner link naming no topic) aborts with the database untouched at the previous revision;
fix the data and re-run. Leftover tables from an interrupted run are dropped first. The app also
writes a backup just before a pending migration (`backend/main.py`).

The mapping rules live in `backend/modules/tutor/legacy.py` (unit-tested). Topics matching no
rule go to a per-area fallback track ("Code (legacy)") rather than being guessed. Nothing is
deleted: attempts, sessions, mastery and snapshots are untouched; Probability (quant) and Quant
finance are created archived, as asked.

Revision ID: 7d2e4f1a9c03
Revises: 3c7d1e5a9b42
Create Date: 2026-11-25 19:10:00.000000

"""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from alembic import op

from backend.modules.tutor import legacy

log = logging.getLogger("alembic.runtime.migration")

revision: str = "7d2e4f1a9c03"
down_revision: str | None = "3c7d1e5a9b42"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S.%f")


def _rows(sql: str, **params: Any) -> list[Any]:
    return list(op.get_bind().execute(sa.text(sql), params).all())


def _exec(sql: str, **params: Any) -> None:
    op.get_bind().execute(sa.text(sql), params)


# --- upgrade ------------------------------------------------------------------------------


def _has_table(name: str) -> bool:
    return bool(_rows("SELECT name FROM sqlite_master WHERE type = 'table' AND name = :n", n=name))


def _has_column(table: str, column: str) -> bool:
    return any(r.name == column for r in _rows(f"PRAGMA table_info({table})"))


def _track_order(slug: str) -> tuple[bool, int, str]:
    order = [t.slug for t in legacy.LEGACY_TRACKS]
    return (slug not in order, order.index(slug) if slug in order else 0, slug)


def upgrade() -> None:
    # 0. Read and validate everything first. A data problem raises here, before any DDL, so the
    #    database stays at the previous revision and the migration can simply be re-run after
    #    the fix (SQLite DDL is not covered by Alembic's transaction).
    topics = _rows("SELECT id, area, name, slug, sort_order FROM tutor_topics ORDER BY id")
    old_key = {(str(t.area), str(t.slug)): int(t.id) for t in topics}
    plan: dict[int, tuple[legacy.LegacyTrack, str]] = {
        int(t.id): legacy.classify(str(t.area), str(t.name)) for t in topics
    }
    groups: dict[str, legacy.LegacyTrack] = {}
    for track, _ in plan.values():
        groups.setdefault(track.slug, track)
    ordered = sorted(groups.values(), key=lambda t: _track_order(t.slug))
    new_slug: dict[int, str] = {}
    seen: dict[tuple[str, str], int] = {}
    for topic_id, (track, name) in plan.items():
        slug = _slugify(name)
        key = (track.slug, slug)
        if key in seen:
            raise RuntimeError(
                f"topic {topic_id} ({name!r}) would share slug {slug!r} with topic {seen[key]} in "
                f"track {track.slug}; rename one of them before migrating"
            )
        seen[key] = topic_id
        new_slug[topic_id] = slug
    links = _rows("SELECT id, block_id, area, topic_slug FROM plan_block_topics ORDER BY id")
    link_topic: dict[int, int] = {}
    orphans: list[str] = []
    for link in links:
        topic_id = old_key.get((str(link.area), str(link.topic_slug)))
        if topic_id is None:
            by_slug = [tid for (_, s), tid in old_key.items() if s == str(link.topic_slug)]
            topic_id = by_slug[0] if len(by_slug) == 1 else None
        if topic_id is None:
            orphans.append(f"block {link.block_id}: {link.area}:{link.topic_slug}")
            continue
        link_topic[int(link.id)] = topic_id
    if orphans:
        raise RuntimeError(
            "plan block topics that match no tutor topic (delete or fix them, then re-run): "
            + "; ".join(orphans)
        )
    pairs = [(int(link.block_id), link_topic[int(link.id)]) for link in links]
    duplicate_links = len(pairs) - len(set(pairs))
    if duplicate_links:
        log.warning("tutor_tracks: %d duplicate block-topic link(s) merged", duplicate_links)

    # 1. Tables and columns (leftovers of an interrupted run are dropped first, so re-running
    #    after an unexpected failure works as long as `tutor_topics` still has its `area`).
    for leftover in (
        "tutor_topics_new",
        "plan_block_topics_new",
        "stat_snapshot_tracks",
        "tutor_tracks",
    ):
        if _has_table(leftover):
            _exec(f"DROP TABLE {leftover}")
    op.create_table(
        "tutor_tracks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("colour", sa.String(length=16), nullable=True),
        sa.Column("icon", sa.String(length=40), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("weight", sa.Double(), nullable=False),
        sa.Column("target_level", sa.Integer(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("plan_track_key", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    now = _now()
    track_ids: dict[str, int] = {}
    for i, track in enumerate(ordered):
        _exec(
            "INSERT INTO tutor_tracks (name, slug, description, status, weight, target_level, "
            "sort_order, plan_track_key, created_at, archived_at) VALUES (:name, :slug, "
            ":description, :status, 1.0, 4, :sort_order, :plan_track_key, :created_at, :archived_at)",
            name=track.name,
            slug=track.slug,
            description=track.description,
            status=track.status,
            sort_order=i,
            plan_track_key=track.plan_track_key,
            created_at=now,
            archived_at=now if track.status == "archived" else None,
        )
        track_ids[track.slug] = int(
            _rows("SELECT id FROM tutor_tracks WHERE slug = :s", s=track.slug)[0].id
        )

    # 2. Topics: track, stripped name, fresh slug; then a rebuild with the new constraints
    #    (SQLite cannot alter them in place). Foreign keys are off on the migration connection,
    #    so dropping the old table never cascades into attempts or mastery.
    with op.batch_alter_table("tutor_topics", schema=None) as batch_op:
        if not _has_column("tutor_topics", "track_id"):
            batch_op.add_column(sa.Column("track_id", sa.Integer(), nullable=True))
        if not _has_column("tutor_topics", "archived_at"):
            batch_op.add_column(sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
    for topic_id, (track, name) in plan.items():
        _exec(
            "UPDATE tutor_topics SET track_id = :tid, name = :name, slug = :slug WHERE id = :id",
            tid=track_ids[track.slug],
            name=name,
            slug=new_slug[topic_id],
            id=topic_id,
        )
    _exec("UPDATE tutor_topics SET archived_at = :now WHERE active = 0", now=now)
    _exec(
        "CREATE TABLE tutor_topics_new ("
        "id INTEGER NOT NULL, track_id INTEGER NOT NULL, name VARCHAR(80) NOT NULL, "
        "slug VARCHAR(80) NOT NULL, sort_order INTEGER NOT NULL, active BOOLEAN NOT NULL, "
        "archived_at DATETIME, created_at DATETIME NOT NULL, PRIMARY KEY (id), "
        "CONSTRAINT uq_tutor_topic_track_slug UNIQUE (track_id, slug), "
        "FOREIGN KEY(track_id) REFERENCES tutor_tracks (id))"
    )
    _exec(
        "INSERT INTO tutor_topics_new (id, track_id, name, slug, sort_order, active, archived_at, "
        "created_at) SELECT id, track_id, name, slug, sort_order, active, archived_at, created_at "
        "FROM tutor_topics"
    )
    _exec("DROP TABLE tutor_topics")
    _exec("ALTER TABLE tutor_topics_new RENAME TO tutor_topics")
    _exec("CREATE INDEX ix_tutor_topics_track_id ON tutor_topics (track_id)")

    # 3. Attempts: the area was a denormalised copy of the topic's; the topic's track replaces it.
    if _has_column("tutor_attempts", "area"):
        _exec("ALTER TABLE tutor_attempts DROP COLUMN area")

    # 4. Planner links: (area, slug) → topic id (+ the topic's new slug for display).
    if not _has_column("plan_block_topics", "topic_id"):
        op.add_column("plan_block_topics", sa.Column("topic_id", sa.Integer(), nullable=True))
    for link_id, topic_id in link_topic.items():
        _exec(
            "UPDATE plan_block_topics SET topic_id = :tid, topic_slug = :slug WHERE id = :id",
            tid=topic_id,
            slug=new_slug[topic_id],
            id=link_id,
        )
    _exec(
        "CREATE TABLE plan_block_topics_new ("
        "id INTEGER NOT NULL, block_id INTEGER NOT NULL, topic_id INTEGER NOT NULL, "
        "topic_slug VARCHAR(80) NOT NULL, PRIMARY KEY (id), "
        "CONSTRAINT uq_plan_block_topic UNIQUE (block_id, topic_id), "
        "FOREIGN KEY(block_id) REFERENCES plan_blocks (id) ON DELETE CASCADE)"
    )
    _exec(
        "INSERT OR IGNORE INTO plan_block_topics_new (id, block_id, topic_id, topic_slug) "
        "SELECT id, block_id, topic_id, topic_slug FROM plan_block_topics ORDER BY id"
    )
    _exec("DROP TABLE plan_block_topics")
    _exec("ALTER TABLE plan_block_topics_new RENAME TO plan_block_topics")
    _exec("CREATE INDEX ix_plan_block_topics_block_id ON plan_block_topics (block_id)")
    _exec("CREATE INDEX ix_plan_block_topics_topic_id ON plan_block_topics (topic_id)")

    # 5. Plan blocks: `area` → `learning_track` (first linked topic's track, else the area's
    #    unprefixed track when this database has it).
    if not _has_column("plan_blocks", "learning_track"):
        op.add_column(
            "plan_blocks", sa.Column("learning_track", sa.String(length=80), nullable=True)
        )
    track_slug_of_topic = {tid: track.slug for tid, (track, _) in plan.items()}
    first_topic: dict[int, int] = {}
    for link in _rows("SELECT block_id, topic_id FROM plan_block_topics ORDER BY id"):
        first_topic.setdefault(int(link.block_id), int(link.topic_id))
    area_track = {
        t.area: t.slug for t in legacy.LEGACY_TRACKS if t.prefix is None and t.slug in track_ids
    }
    if _has_column("plan_blocks", "area"):
        for block in _rows(
            "SELECT id, area FROM plan_blocks WHERE area IS NOT NULL OR id IN "
            "(SELECT block_id FROM plan_block_topics)"
        ):
            topic_id = first_topic.get(int(block.id))
            slug = track_slug_of_topic.get(topic_id) if topic_id is not None else None
            if slug is None and block.area:
                slug = area_track.get(str(block.area))
            if slug is not None:
                _exec(
                    "UPDATE plan_blocks SET learning_track = :s WHERE id = :id",
                    s=slug,
                    id=int(block.id),
                )
        _exec("ALTER TABLE plan_blocks DROP COLUMN area")

    # 6. Stats: `tutor_area` sources → one `tutor_track` source per track now holding the topics
    #    the old source matched. The old weight is split evenly across them so the attribute's
    #    balance against its other sources is unchanged; a source matching nothing is dropped.
    def starts(name: str, prefix: Any) -> bool:
        return bool(prefix) and name.lower().startswith(str(prefix).lower())

    attribute_ids = {
        int(r.attribute_id)
        for r in _rows(
            "SELECT DISTINCT attribute_id FROM stat_attribute_sources WHERE kind = 'tutor_area'"
        )
    }
    for attribute_id in sorted(attribute_ids):
        sources = _rows(
            "SELECT id, kind, ref, topic_prefix, exclude_prefix, window_days, weight, fallback, "
            "value, value_day FROM stat_attribute_sources WHERE attribute_id = :a "
            "ORDER BY sort_order, id",
            a=attribute_id,
        )
        rebuilt: list[dict[str, Any]] = []
        for src in sources:
            if src.kind != "tutor_area":
                rebuilt.append(dict(src._mapping))
                continue
            matched = [
                t
                for t in topics
                if str(t.area).lower() == str(src.ref or "").lower()
                and (not src.topic_prefix or starts(str(t.name), src.topic_prefix))
                and not (src.exclude_prefix and starts(str(t.name), src.exclude_prefix))
            ]
            slugs = sorted({plan[int(t.id)][0].slug for t in matched}, key=_track_order)
            for slug in slugs:
                rebuilt.append(
                    {
                        "kind": "tutor_track",
                        "ref": slug,
                        "topic_prefix": None,
                        "exclude_prefix": None,
                        "window_days": None,
                        "weight": round(float(src.weight) / len(slugs), 4),
                        "fallback": src.fallback,
                        "value": None,
                        "value_day": None,
                    }
                )
        _exec("DELETE FROM stat_attribute_sources WHERE attribute_id = :a", a=attribute_id)
        for i, src in enumerate(rebuilt):
            _exec(
                "INSERT INTO stat_attribute_sources (attribute_id, kind, ref, topic_prefix, "
                "exclude_prefix, window_days, weight, fallback, value, value_day, sort_order) VALUES "
                "(:a, :kind, :ref, :topic_prefix, :exclude_prefix, :window_days, :weight, :fallback, "
                ":value, :value_day, :sort_order)",
                a=attribute_id,
                kind=src["kind"],
                ref=src["ref"],
                topic_prefix=src["topic_prefix"],
                exclude_prefix=src["exclude_prefix"],
                window_days=src["window_days"],
                weight=src["weight"],
                fallback=src["fallback"],
                value=src["value"],
                value_day=src["value_day"],
                sort_order=i,
            )
    with op.batch_alter_table("stat_attribute_sources", schema=None) as batch_op:
        batch_op.alter_column("ref", existing_type=sa.String(length=40), type_=sa.String(length=80))

    # 7. Snapshots: overall figure + per-track rows (old snapshots keep their values, no rows).
    if not _has_column("stat_snapshots", "overall_progress"):
        op.add_column("stat_snapshots", sa.Column("overall_progress", sa.Double(), nullable=True))
    op.create_table(
        "stat_snapshot_tracks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("snapshot_id", sa.Integer(), nullable=False),
        sa.Column("track_id", sa.Integer(), nullable=False),
        sa.Column("track_slug", sa.String(length=80), nullable=False),
        sa.Column("track_name", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("weight", sa.Double(), nullable=False),
        sa.Column("target_level", sa.Integer(), nullable=False),
        sa.Column("progress", sa.Double(), nullable=True),
        sa.Column("mean_level", sa.Double(), nullable=True),
        sa.Column("topics", sa.Integer(), nullable=False),
        sa.Column("topics_seen", sa.Integer(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["snapshot_id"], ["stat_snapshots.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_stat_snapshot_tracks_snapshot_id", "stat_snapshot_tracks", ["snapshot_id"])
    op.create_index("ix_stat_snapshot_tracks_track_id", "stat_snapshot_tracks", ["track_id"])
    op.create_index("ix_stat_snapshot_tracks_track_slug", "stat_snapshot_tracks", ["track_slug"])


# --- downgrade (best effort: prefixes and areas come back from the legacy rules) -----------


def downgrade() -> None:
    op.drop_index("ix_stat_snapshot_tracks_track_slug", table_name="stat_snapshot_tracks")
    op.drop_index("ix_stat_snapshot_tracks_track_id", table_name="stat_snapshot_tracks")
    op.drop_index("ix_stat_snapshot_tracks_snapshot_id", table_name="stat_snapshot_tracks")
    op.drop_table("stat_snapshot_tracks")
    _exec("ALTER TABLE stat_snapshots DROP COLUMN overall_progress")

    tracks = {int(t.id): str(t.slug) for t in _rows("SELECT id, slug FROM tutor_tracks")}
    # stats sources: tutor_track → tutor_area (ref = the track's legacy area, prefix restored)
    for src in _rows("SELECT id, ref FROM stat_attribute_sources WHERE kind = 'tutor_track'"):
        slug = str(src.ref or "")
        prefix = next((t.prefix for t in legacy.LEGACY_TRACKS if t.slug == slug), None)
        _exec(
            "UPDATE stat_attribute_sources SET kind = 'tutor_area', ref = :area, topic_prefix = :p "
            "WHERE id = :id",
            area=legacy.legacy_area_for(slug),
            p=prefix,
            id=int(src.id),
        )
    with op.batch_alter_table("stat_attribute_sources", schema=None) as batch_op:
        batch_op.alter_column("ref", existing_type=sa.String(length=80), type_=sa.String(length=40))

    # plan blocks: learning_track → area
    op.add_column("plan_blocks", sa.Column("area", sa.String(length=8), nullable=True))
    for block in _rows(
        "SELECT id, learning_track FROM plan_blocks WHERE learning_track IS NOT NULL"
    ):
        _exec(
            "UPDATE plan_blocks SET area = :a WHERE id = :id",
            a=legacy.legacy_area_for(str(block.learning_track)),
            id=int(block.id),
        )
    _exec("ALTER TABLE plan_blocks DROP COLUMN learning_track")

    # topics: prefixed names, area column, old constraint
    topics = _rows("SELECT id, track_id, name FROM tutor_topics")
    op.add_column("tutor_topics", sa.Column("area", sa.String(length=32), nullable=True))
    names: dict[int, tuple[str, str, str]] = {}
    for t in topics:
        slug = tracks.get(int(t.track_id), "")
        name = legacy.legacy_name_for(slug, str(t.name))
        names[int(t.id)] = (legacy.legacy_area_for(slug), name, _slugify(name))
    for topic_id, (area, name, slug) in names.items():
        _exec(
            "UPDATE tutor_topics SET area = :area, name = :name, slug = :slug WHERE id = :id",
            area=area,
            name=name,
            slug=slug,
            id=topic_id,
        )
    _exec(
        "CREATE TABLE tutor_topics_old ("
        "id INTEGER NOT NULL, area VARCHAR(32) NOT NULL, name VARCHAR(80) NOT NULL, "
        "slug VARCHAR(80) NOT NULL, sort_order INTEGER NOT NULL, active BOOLEAN NOT NULL, "
        "created_at DATETIME NOT NULL, PRIMARY KEY (id), "
        "CONSTRAINT uq_tutor_topic_area_slug UNIQUE (area, slug))"
    )
    _exec(
        "INSERT INTO tutor_topics_old (id, area, name, slug, sort_order, active, created_at) "
        "SELECT id, area, name, slug, sort_order, active, created_at FROM tutor_topics"
    )
    _exec("DROP TABLE tutor_topics")
    _exec("ALTER TABLE tutor_topics_old RENAME TO tutor_topics")

    # planner links: back to (area, slug)
    _exec(
        "CREATE TABLE plan_block_topics_old ("
        "id INTEGER NOT NULL, block_id INTEGER NOT NULL, area VARCHAR(8) NOT NULL, "
        "topic_slug VARCHAR(80) NOT NULL, PRIMARY KEY (id), UNIQUE (block_id, area, topic_slug), "
        "FOREIGN KEY(block_id) REFERENCES plan_blocks (id) ON DELETE CASCADE)"
    )
    for link in _rows("SELECT id, block_id, topic_id FROM plan_block_topics ORDER BY id"):
        area, _, slug = names.get(int(link.topic_id), ("Code", "", ""))
        if slug:
            _exec(
                "INSERT OR IGNORE INTO plan_block_topics_old (id, block_id, area, topic_slug) "
                "VALUES (:id, :b, :a, :s)",
                id=int(link.id),
                b=int(link.block_id),
                a=area,
                s=slug,
            )
    _exec("DROP TABLE plan_block_topics")
    _exec("ALTER TABLE plan_block_topics_old RENAME TO plan_block_topics")
    _exec("CREATE INDEX ix_plan_block_topics_block_id ON plan_block_topics (block_id)")

    # attempts: denormalised area again
    op.add_column("tutor_attempts", sa.Column("area", sa.String(length=32), nullable=True))
    _exec(
        "UPDATE tutor_attempts SET area = (SELECT area FROM tutor_topics t WHERE t.id = "
        "tutor_attempts.topic_id)"
    )
    op.drop_table("tutor_tracks")
