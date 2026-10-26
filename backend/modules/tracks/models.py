from __future__ import annotations

from datetime import datetime

from sqlalchemy import Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.clock import now_utc
from backend.core.db import Base, UTCDateTime, str_enum
from backend.core.types import CurriculumItemKind, ItemStatus, PresetKind


class Track(Base):
    """A priority track (Tier 1–3). Sessions, questions and blocks reference `key` as a string."""

    __tablename__ = "tracks"

    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    tier: Mapped[int] = mapped_column(default=2)
    weight: Mapped[float] = mapped_column(Float, default=0.5)
    weekly_target_minutes: Mapped[int] = mapped_column(default=0)
    color: Mapped[str | None] = mapped_column(String(16))
    url: Mapped[str | None] = mapped_column(String(500))
    default_preset: Mapped[PresetKind] = mapped_column(
        str_enum(PresetKind), default=PresetKind.DEEPWORK
    )
    description: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(default=True)
    sort_order: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)


class CurriculumItem(Base):
    """An ordered milestone / lesson / resource on a track. TradingInterview course modules are
    items with `kind=module` on the `tradinginterview` track; progress is logged by hand."""

    __tablename__ = "curriculum_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    track_key: Mapped[str] = mapped_column(ForeignKey("tracks.key", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    kind: Mapped[CurriculumItemKind] = mapped_column(
        str_enum(CurriculumItemKind), default=CurriculumItemKind.MILESTONE
    )
    order: Mapped[int] = mapped_column(default=0)
    est_minutes: Mapped[int | None] = mapped_column()
    url: Mapped[str | None] = mapped_column(String(500))
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ItemStatus] = mapped_column(str_enum(ItemStatus), default=ItemStatus.TODO)
    progress_pct: Mapped[int] = mapped_column(default=0)
    time_spent_minutes: Mapped[int] = mapped_column(default=0)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)

    progress_logs: Mapped[list[CurriculumProgressLog]] = relationship(
        back_populates="item", cascade="all, delete-orphan", passive_deletes=True
    )


class CurriculumProgressLog(Base):
    """One row per manual progress entry, so weekly minutes and history stay queryable."""

    __tablename__ = "curriculum_progress_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(
        ForeignKey("curriculum_items.id", ondelete="CASCADE"), index=True
    )
    day_key: Mapped[str] = mapped_column(String(10), index=True)
    minutes_added: Mapped[int] = mapped_column(default=0)
    pct_after: Mapped[int] = mapped_column(default=0)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)

    item: Mapped[CurriculumItem] = relationship(back_populates="progress_logs")


# M2 adds Project and ProjectLogEntry.
