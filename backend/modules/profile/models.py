from __future__ import annotations

from datetime import datetime

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.clock import now_utc
from backend.core.db import Base, UTCDateTime, str_enum
from backend.modules.profile.enums import SnapshotTrigger, StatSourceKind


class StatAttribute(Base):
    __tablename__ = "stat_attributes"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    sort_order: Mapped[int] = mapped_column(default=0)
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)

    sources: Mapped[list[StatAttributeSource]] = relationship(
        back_populates="attribute",
        cascade="all, delete-orphan",
        order_by="StatAttributeSource.sort_order, StatAttributeSource.id",
    )


class StatAttributeSource(Base):
    __tablename__ = "stat_attribute_sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    attribute_id: Mapped[int] = mapped_column(
        ForeignKey("stat_attributes.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[StatSourceKind] = mapped_column(str_enum(StatSourceKind))
    ref: Mapped[str | None] = mapped_column(String(80))
    topic_prefix: Mapped[str | None] = mapped_column(String(40))
    exclude_prefix: Mapped[str | None] = mapped_column(String(40))
    window_days: Mapped[int | None]
    weight: Mapped[float] = mapped_column(default=1.0)
    fallback: Mapped[bool] = mapped_column(default=False)
    value: Mapped[float | None]
    value_day: Mapped[str | None] = mapped_column(String(10))
    sort_order: Mapped[int] = mapped_column(default=0)

    attribute: Mapped[StatAttribute] = relationship(back_populates="sources")


class StatSnapshot(Base):
    __tablename__ = "stat_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True)
    taken_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)
    day_key: Mapped[str] = mapped_column(String(10), index=True)
    label: Mapped[str | None] = mapped_column(String(80))
    note: Mapped[str | None] = mapped_column(Text)
    trigger: Mapped[SnapshotTrigger] = mapped_column(str_enum(SnapshotTrigger))
    # Overall learning-track progress (0–100) at the time; None on snapshots taken before
    # tracks existed (2026-11-25).
    overall_progress: Mapped[float | None]

    values: Mapped[list[StatSnapshotValue]] = relationship(
        back_populates="snapshot",
        cascade="all, delete-orphan",
        order_by="StatSnapshotValue.sort_order, StatSnapshotValue.id",
    )
    tracks: Mapped[list[StatSnapshotTrack]] = relationship(
        back_populates="snapshot",
        cascade="all, delete-orphan",
        order_by="StatSnapshotTrack.sort_order, StatSnapshotTrack.id",
    )


class StatSnapshotValue(Base):
    __tablename__ = "stat_snapshot_values"

    id: Mapped[int] = mapped_column(primary_key=True)
    snapshot_id: Mapped[int] = mapped_column(
        ForeignKey("stat_snapshots.id", ondelete="CASCADE"), index=True
    )
    attribute_key: Mapped[str] = mapped_column(String(40), index=True)
    attribute_name: Mapped[str] = mapped_column(String(80))
    score: Mapped[float | None]
    confidence: Mapped[float] = mapped_column(default=0.0)
    basis: Mapped[str] = mapped_column(String(300))
    sort_order: Mapped[int] = mapped_column(default=0)

    snapshot: Mapped[StatSnapshot] = relationship(back_populates="values")


class StatSnapshotTrack(Base):
    """Per-track progress frozen with a snapshot (active tracks only, as they were then)."""

    __tablename__ = "stat_snapshot_tracks"

    id: Mapped[int] = mapped_column(primary_key=True)
    snapshot_id: Mapped[int] = mapped_column(
        ForeignKey("stat_snapshots.id", ondelete="CASCADE"), index=True
    )
    track_id: Mapped[int] = mapped_column(index=True)  # opaque tutor track id (no FK)
    track_slug: Mapped[str] = mapped_column(String(80), index=True)
    track_name: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(16))
    weight: Mapped[float] = mapped_column(default=1.0)
    target_level: Mapped[int] = mapped_column(default=4)
    progress: Mapped[float | None]
    mean_level: Mapped[float | None]
    topics: Mapped[int] = mapped_column(default=0)
    topics_seen: Mapped[int] = mapped_column(default=0)
    attempts: Mapped[int] = mapped_column(default=0)
    sort_order: Mapped[int] = mapped_column(default=0)

    snapshot: Mapped[StatSnapshot] = relationship(back_populates="tracks")
