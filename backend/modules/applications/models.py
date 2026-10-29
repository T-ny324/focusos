from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Date, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.clock import now_utc
from backend.core.db import Base, UTCDateTime, str_enum
from backend.core.types import ApplicationStage, RoleType


class Application(Base):
    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(primary_key=True)
    company: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(160))
    role_type: Mapped[RoleType] = mapped_column(str_enum(RoleType), default=RoleType.OTHER)
    stage: Mapped[ApplicationStage] = mapped_column(
        str_enum(ApplicationStage), default=ApplicationStage.TO_APPLY, index=True
    )
    next_action: Mapped[str | None] = mapped_column(String(300))
    deadline: Mapped[date | None] = mapped_column(Date, index=True)
    url: Mapped[str | None] = mapped_column(String(500))
    priority: Mapped[int] = mapped_column(default=2)
    notes: Mapped[str | None] = mapped_column(Text)
    applied_day: Mapped[str | None] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)
