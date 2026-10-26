"""Habits service — the module's public interface. Other modules import *only* this and schemas.py.

Streak rules (see README):
- A "true daily" habit (cadence daily, target 7/week) counts consecutive logical days. An
  unchecked *today* never breaks the streak: it is counted from yesterday instead.
- Every other habit (weekly, or daily with target < 7) counts consecutive ISO weeks (Mon–Sun)
  that met `target_per_week`; the current week counts as soon as it is met.
- Never miss twice: daily → yesterday missed and today still unchecked. Weekly-target → today
  unchecked and the target can only be hit if every remaining day of the week is checked.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.clock import (
    DayKey,
    day_key_for,
    days_in_range,
    now_utc,
    parse_day_key,
    shift_day,
    today_key,
    week_bounds,
    week_key_for,
    weekday,
)
from backend.core.domain_events import HabitChecked, HabitUnchecked
from backend.core.events import bus
from backend.core.types import HabitCadence
from backend.modules.habits import schemas
from backend.modules.habits.models import Habit, HabitCheck


class HabitNotFoundError(LookupError):
    pass


class HabitConflictError(ValueError):
    """A habit with that name already exists (names are unique)."""


@dataclass(frozen=True)
class _Stats:
    current_streak: int
    longest_streak: int
    checks_this_week: int
    last_checked_day: DayKey | None
    checked_today: bool
    missed_yesterday: bool
    warning: bool


def _is_true_daily(habit: Habit) -> bool:
    return habit.cadence == HabitCadence.DAILY and habit.target_per_week >= 7


def _normalise_day_key(day_key: DayKey | None) -> DayKey:
    """Today when omitted; otherwise validated and canonicalised (ValueError if malformed)."""
    if day_key is None:
        return today_key()
    return parse_day_key(day_key).isoformat()


def _daily_runs(check_days: set[DayKey], today: DayKey) -> tuple[int, int]:
    """(current, longest) runs of consecutive days. Today may be open (unchecked) without
    breaking the current run."""
    cursor = today if today in check_days else shift_day(today, -1)
    current = 0
    while cursor in check_days:
        current += 1
        cursor = shift_day(cursor, -1)

    longest = run = 0
    prev: DayKey | None = None
    for day in sorted(check_days):
        run = run + 1 if prev is not None and shift_day(prev, 1) == day else 1
        longest = max(longest, run)
        prev = day
    return current, longest


def _weekly_runs(check_days: set[DayKey], today: DayKey, target: int) -> tuple[int, int, int]:
    """(current, longest, checks_this_week) over ISO weeks that met `target`. The current week
    counts as soon as it is met; while it is still open it does not break the run."""
    counts: dict[DayKey, int] = {}  # Monday of the week -> checks in that week
    for day in check_days:
        monday = week_bounds(week_key_for(day))[0]
        counts[monday] = counts.get(monday, 0) + 1
    this_monday = week_bounds(week_key_for(today))[0]
    checks_this_week = counts.get(this_monday, 0)
    met = {monday for monday, n in counts.items() if n >= target}

    cursor = this_monday if this_monday in met else shift_day(this_monday, -7)
    current = 0
    while cursor in met:
        current += 1
        cursor = shift_day(cursor, -7)

    longest = run = 0
    prev: DayKey | None = None
    for monday in sorted(met):
        run = run + 1 if prev is not None and shift_day(prev, 7) == monday else 1
        longest = max(longest, run)
        prev = monday
    return current, longest, checks_this_week


def _stats(habit: Habit, check_days: set[DayKey], today: DayKey) -> _Stats:
    checked_today = today in check_days
    last = max(check_days) if check_days else None
    if _is_true_daily(habit):
        current, longest = _daily_runs(check_days, today)
        monday, sunday = week_bounds(week_key_for(today))
        checks_this_week = sum(1 for d in check_days if monday <= d <= sunday)
        yesterday = shift_day(today, -1)
        existed_yesterday = day_key_for(habit.created_at) <= yesterday
        missed_yesterday = existed_yesterday and yesterday not in check_days
        warning = missed_yesterday and not checked_today
    else:
        current, longest, checks_this_week = _weekly_runs(check_days, today, habit.target_per_week)
        missed_yesterday = False
        days_left = 7 - weekday(today)  # including today
        needed = habit.target_per_week - checks_this_week
        # warn as soon as every remaining day (today included) must be checked to hit the target
        warning = not checked_today and needed > 0 and needed >= days_left
    return _Stats(
        current_streak=current,
        longest_streak=longest,
        checks_this_week=checks_this_week,
        last_checked_day=last,
        checked_today=checked_today,
        missed_yesterday=missed_yesterday,
        warning=warning,
    )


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
        habit = Habit(**data.model_dump(), created_at=now_utc())
        self.session.add(habit)
        self._commit_or_conflict(data.name)
        return habit

    # --- M1 ---------------------------------------------------------------------
    def get(self, habit_id: int) -> Habit:
        habit = self.session.get(Habit, habit_id)
        if habit is None:
            raise HabitNotFoundError(habit_id)
        return habit

    def update(self, habit_id: int, data: schemas.HabitUpdate) -> Habit:
        habit = self.get(habit_id)
        changes = data.model_dump(exclude_unset=True)
        if "active" in changes and changes["active"] != habit.active:
            habit.archived_at = None if changes["active"] else now_utc()
        for field, value in changes.items():
            setattr(habit, field, value)
        self._commit_or_conflict(habit.name)
        return habit

    def archive(self, habit_id: int) -> None:
        """Soft delete: the habit and its checks stay for history. Idempotent."""
        habit = self.get(habit_id)
        if habit.active:
            habit.active = False
            habit.archived_at = now_utc()
            self.session.commit()

    def check(self, habit_id: int, day_key: DayKey | None = None) -> schemas.HabitTodayItem:
        """Idempotent. Publishes HabitChecked (only when a row was actually inserted)."""
        habit = self.get(habit_id)
        day = _normalise_day_key(day_key)
        if day > today_key():
            raise ValueError(f"cannot check a habit for a future day ({day})")
        if self._find_check(habit_id, day) is None:
            self.session.add(HabitCheck(habit_id=habit_id, day_key=day, checked_at=now_utc()))
            self.session.commit()
            bus.publish(HabitChecked(habit_id=habit_id, day_key=day))
        return self._item(habit, day)

    def uncheck(self, habit_id: int, day_key: DayKey | None = None) -> schemas.HabitTodayItem:
        """No-op when the day was not checked. Publishes HabitUnchecked when a row was removed."""
        habit = self.get(habit_id)
        day = _normalise_day_key(day_key)
        row = self._find_check(habit_id, day)
        if row is not None:
            self.session.delete(row)
            self.session.commit()
            bus.publish(HabitUnchecked(habit_id=habit_id, day_key=day))
        return self._item(habit, day)

    def today(self, day_key: DayKey | None = None) -> schemas.HabitsToday:
        day = _normalise_day_key(day_key)
        habits = self.list_habits()
        checks = self._checks_for([h.id for h in habits])
        items = [self._item(h, day, checks.get(h.id, set())) for h in habits]
        return schemas.HabitsToday(
            day_key=day,
            items=items,
            checked=sum(1 for i in items if i.checked),
            total=len(items),
        )

    def streaks(self) -> list[schemas.StreakInfo]:
        """Daily: consecutive days. Weekly: consecutive weeks meeting target_per_week."""
        today = today_key()
        habits = self.list_habits()
        checks = self._checks_for([h.id for h in habits])
        out: list[schemas.StreakInfo] = []
        for habit in habits:
            s = _stats(habit, checks.get(habit.id, set()), today)
            out.append(
                schemas.StreakInfo(
                    habit_id=habit.id,
                    current_streak=s.current_streak,
                    longest_streak=s.longest_streak,
                    last_checked_day=s.last_checked_day,
                    checks_this_week=s.checks_this_week,
                )
            )
        return out

    def heatmap(self, habit_id: int, weeks: int = 26) -> schemas.HabitHeatmap:
        """Cells from the Monday (weeks-1) weeks ago through today. The completion rate only
        counts days on or after the habit's creation day (0.0 when there are none)."""
        habit = self.get(habit_id)
        weeks = max(1, weeks)
        today = today_key()
        start = shift_day(week_bounds(week_key_for(today))[0], -7 * (weeks - 1))
        check_days = self._checks_for([habit_id]).get(habit_id, set())
        days = days_in_range(start, today)
        created_day = day_key_for(habit.created_at)
        eligible = [d for d in days if d >= created_day]
        hits = sum(1 for d in eligible if d in check_days)
        return schemas.HabitHeatmap(
            habit_id=habit_id,
            weeks=weeks,
            cells=[schemas.HeatmapCell(day_key=d, checked=d in check_days) for d in days],
            completion_rate=hits / len(eligible) if eligible else 0.0,
        )

    def never_miss_twice_flags(self, day_key: DayKey | None = None) -> list[int]:
        """Ids of active habits whose never-miss-twice warning is on for the day."""
        return [i.habit.id for i in self.today(day_key).items if i.never_miss_twice_warning]

    def checked_count(self, day_key: DayKey) -> tuple[int, int]:
        """(checked, total active) for a day — used by planner MVD and profile."""
        day = _normalise_day_key(day_key)
        ids = [h.id for h in self.list_habits()]
        if not ids:
            return 0, 0
        stmt = select(HabitCheck.habit_id).where(
            HabitCheck.habit_id.in_(ids), HabitCheck.day_key == day
        )
        return len(set(self.session.scalars(stmt).all())), len(ids)

    # --- internals ----------------------------------------------------------------
    def _commit_or_conflict(self, name: str) -> None:
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise HabitConflictError(name) from exc

    def _find_check(self, habit_id: int, day: DayKey) -> HabitCheck | None:
        stmt = select(HabitCheck).where(HabitCheck.habit_id == habit_id, HabitCheck.day_key == day)
        return self.session.scalars(stmt).first()

    def _checks_for(self, habit_ids: list[int]) -> dict[int, set[DayKey]]:
        out: dict[int, set[DayKey]] = {}
        if not habit_ids:
            return out
        stmt = select(HabitCheck.habit_id, HabitCheck.day_key).where(
            HabitCheck.habit_id.in_(habit_ids)
        )
        for habit_id, day in self.session.execute(stmt).all():
            out.setdefault(habit_id, set()).add(day)
        return out

    def _item(
        self, habit: Habit, day: DayKey, check_days: set[DayKey] | None = None
    ) -> schemas.HabitTodayItem:
        if check_days is None:
            check_days = self._checks_for([habit.id]).get(habit.id, set())
        s = _stats(habit, check_days, day)
        return schemas.HabitTodayItem(
            habit=schemas.HabitOut.model_validate(habit),
            checked=s.checked_today,
            streak=s.current_streak,
            missed_yesterday=s.missed_yesterday,
            never_miss_twice_warning=s.warning,
        )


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
