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
    ref: Mapped[str | None] = mapped_column(String(40))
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

    values: Mapped[list[StatSnapshotValue]] = relationship(
        back_populates="snapshot",
        cascade="all, delete-orphan",
        order_by="StatSnapshotValue.sort_order, StatSnapshotValue.id",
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
