"""Habits service — the module's public interface. Other modules import *only* this and schemas.py.

Implemented in M0: list_habits, create, seed. Everything else: M1.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.clock import DayKey
from backend.modules.habits import schemas
from backend.modules.habits.models import Habit


class HabitsService:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- M0 ---------------------------------------------------------------------
    def list_habits(self, *, include_inactive: bool = False) -> list[Habit]:
        stmt = select(Habit).order_by(Habit.sort_order, Habit.id)
        if not include_inactive:
            stmt = stmt.where(Habit.active.is_(True))
        return list(self.session.scalars(stmt).all())

    def create(self, data: schemas.HabitCreate) -> Habit:
        habit = Habit(**data.model_dump())
        self.session.add(habit)
        self.session.commit()
        return habit

    # --- M1 ---------------------------------------------------------------------
    def update(self, habit_id: int, data: schemas.HabitUpdate) -> Habit:
        raise NotImplementedError("habits.update: M1")

    def archive(self, habit_id: int) -> None:
        raise NotImplementedError("habits.archive: M1")

    def check(self, habit_id: int, day_key: DayKey | None = None) -> schemas.HabitTodayItem:
        """Idempotent. Publishes HabitChecked."""
        raise NotImplementedError("habits.check: M1")

    def uncheck(self, habit_id: int, day_key: DayKey | None = None) -> schemas.HabitTodayItem:
        """Publishes HabitUnchecked."""
        raise NotImplementedError("habits.uncheck: M1")

    def today(self, day_key: DayKey | None = None) -> schemas.HabitsToday:
        raise NotImplementedError("habits.today: M1")

    def streaks(self) -> list[schemas.StreakInfo]:
        """Daily: consecutive days. Weekly: consecutive weeks meeting target_per_week."""
        raise NotImplementedError("habits.streaks: M1")

    def heatmap(self, habit_id: int, weeks: int = 26) -> schemas.HabitHeatmap:
        raise NotImplementedError("habits.heatmap: M1")

    def never_miss_twice_flags(self, day_key: DayKey | None = None) -> list[int]:
        """Habit ids that were missed yesterday and are unchecked today."""
        raise NotImplementedError("habits.never_miss_twice_flags: M1")

    def checked_count(self, day_key: DayKey) -> tuple[int, int]:
        """(checked, total active) for a day — used by planner MVD and profile."""
        raise NotImplementedError("habits.checked_count: M1")


def seed(session: Session, data: dict[str, Any]) -> int:
    """Insert habits that don't exist yet (matched by name)."""
    existing = {h.name for h in session.scalars(select(Habit)).all()}
    inserted = 0
    for i, item in enumerate(data.get("items", [])):
        payload = schemas.HabitCreate(sort_order=i, **item)
        if payload.name in existing:
            continue
        session.add(Habit(**payload.model_dump()))
        inserted += 1
    session.commit()
    return inserted
