"""User preferences: a key/value JSON store that every module may read.

Seeded from seed/prefs.yaml; edited from the Settings page. Keys are documented in seed/prefs.yaml.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import JSON, String, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from backend.core.clock import now_utc
from backend.core.db import Base, SessionDep, UTCDateTime


class Preference(Base):
    __tablename__ = "preferences"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)


class PrefOut(BaseModel):
    key: str
    value: Any
    updated_at: datetime


class PrefSet(BaseModel):
    value: Any


class PrefsService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, key: str, default: Any = None) -> Any:
        row = self.session.get(Preference, key)
        return default if row is None else row.value

    def get_all(self) -> dict[str, Any]:
        rows = self.session.scalars(select(Preference).order_by(Preference.key)).all()
        return {r.key: r.value for r in rows}

    def set(self, key: str, value: Any) -> Preference:
        row = self.session.get(Preference, key)
        if row is None:
            row = Preference(key=key, value=value, updated_at=now_utc())
            self.session.add(row)
        else:
            row.value = value
            row.updated_at = now_utc()
        self.session.commit()
        return row

    def delete(self, key: str) -> bool:
        row = self.session.get(Preference, key)
        if row is None:
            return False
        self.session.delete(row)
        self.session.commit()
        return True

    def seed(self, data: dict[str, Any]) -> int:
        """Insert missing keys only; never overwrite what the user has edited."""
        inserted = 0
        for key, value in data.items():
            if self.session.get(Preference, key) is None:
                self.session.add(Preference(key=key, value=value, updated_at=now_utc()))
                inserted += 1
        self.session.commit()
        return inserted

    # --- typed helpers used by several modules -------------------------------------

    def budget_minutes(self, weekday: int) -> int:
        """Planner budget for a weekday (0 = Monday)."""
        budgets = self.get("budget_minutes", {})
        names = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
        default = 480 if weekday < 5 else 240
        value = budgets.get(names[weekday], default) if isinstance(budgets, dict) else default
        return int(value)

    def preset(self, kind: str) -> dict[str, int]:
        presets = self.get("presets", {})
        fallback = {"pomodoro": {"work": 25, "break": 5}, "deepwork": {"work": 50, "break": 10}}
        value = presets.get(kind) if isinstance(presets, dict) else None
        return dict(value or fallback.get(kind, {"work": 50, "break": 10}))


router = APIRouter()


@router.get("", response_model=dict[str, Any])
def read_all(session: SessionDep) -> dict[str, Any]:
    return PrefsService(session).get_all()


@router.get("/{key}", response_model=PrefOut)
def read_one(key: str, session: SessionDep) -> Preference:
    row = session.get(Preference, key)
    if row is None:
        raise HTTPException(status_code=404, detail=f"preference {key!r} not set")
    return row


@router.put("/{key}", response_model=PrefOut)
def write_one(key: str, body: PrefSet, session: SessionDep) -> Preference:
    if not key or len(key) > 64:
        raise HTTPException(status_code=422, detail="invalid key")
    return PrefsService(session).set(key, body.value)


@router.delete("/{key}", status_code=204)
def delete_one(key: str, session: SessionDep) -> None:
    if not PrefsService(session).delete(key):
        raise HTTPException(status_code=404, detail=f"preference {key!r} not set")
