"""ORM models for the planner. Every timestamp is an aware-UTC `UTCDateTime`.

`track_key` is a plain string and `session_id` an opaque int: no foreign keys cross module
boundaries. `start_time`/`end_time` are wall-clock times inside the plan's logical day
(04:00 rollover), so a block at 01:00 belongs to the *previous* calendar date's plan.
"""

from __future__ import annotations

from datetime import datetime, time

from sqlalchemy import JSON, ForeignKey, String, Time
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.clock import now_utc
from backend.core.db import Base, UTCDateTime, str_enum
from backend.core.types import (
    BlockKind,
    BlockStatus,
    PlanSource,
    PlanStatus,
    PresetKind,
    SkipReason,
)


class Plan(Base):
    """One plan per logical day."""

    __tablename__ = "plans"

    id: Mapped[int] = mapped_column(primary_key=True)
    day_key: Mapped[str] = mapped_column(String(10), unique=True, index=True)
    status: Mapped[PlanStatus] = mapped_column(str_enum(PlanStatus), default=PlanStatus.DRAFT)
    source: Mapped[PlanSource] = mapped_column(str_enum(PlanSource), default=PlanSource.MANUAL)
    available_minutes: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)

    blocks: Mapped[list[PlanBlock]] = relationship(
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="[PlanBlock.order, PlanBlock.id]",
    )


class PlanBlock(Base):
    """A time block: an implementation intention linked to a track."""

    __tablename__ = "plan_blocks"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    order: Mapped[int] = mapped_column(default=0)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    planned_minutes: Mapped[int] = mapped_column(default=0)
    track_key: Mapped[str] = mapped_column(String(64), index=True)
    action: Mapped[str] = mapped_column(String(300))
    place: Mapped[str | None] = mapped_column(String(80))
    kind: Mapped[BlockKind] = mapped_column(str_enum(BlockKind), default=BlockKind.FOCUS)
    preset: Mapped[PresetKind | None] = mapped_column(str_enum(PresetKind))
    status: Mapped[BlockStatus] = mapped_column(
        str_enum(BlockStatus), default=BlockStatus.PLANNED, index=True
    )
    skip_reason: Mapped[SkipReason | None] = mapped_column(str_enum(SkipReason))
    skip_note: Mapped[str | None] = mapped_column(String(300))
    session_id: Mapped[int | None] = mapped_column(index=True)
    actual_minutes: Mapped[int | None] = mapped_column()
    review_item_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)

    plan: Mapped[Plan] = relationship(back_populates="blocks")
