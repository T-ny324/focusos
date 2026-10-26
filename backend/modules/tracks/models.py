from __future__ import annotations

from datetime import datetime

from sqlalchemy import Float, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.clock import now_utc
from backend.core.db import Base, UTCDateTime, str_enum
from backend.core.types import PresetKind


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


# M1 adds CurriculumItem (incl. TradingInterview modules). M2 adds Project and ProjectLogEntry.
