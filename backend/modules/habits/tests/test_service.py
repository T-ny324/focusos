"""Pure service tests on an empty in-memory DB (`db` fixture); time is frozen via `freeze`."""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.domain_events import HabitChecked, HabitUnchecked
from backend.core.events import bus
from backend.core.types import HabitCadence
from backend.modules.habits import schemas
from backend.modules.habits.models import Habit, HabitCheck
from backend.modules.habits.service import HabitConflictError, HabitNotFoundError, HabitsService
from backend.modules.habits.tests.conftest import Freeze

# ISO week 43 of 2026 runs Mon 2026-10-19 .. Sun 2026-10-25.
MON, WED, THU, FRI, SUN = "2026-10-19", "2026-10-21", "2026-10-22", "2026-10-23", "2026-10-25"


def make_habit(
    db: Session,
    freeze: Freeze,
    name: str,
    *,
    created: str = "2026-09-01",
    cadence: HabitCadence = HabitCadence.DAILY,
    target: int = 7,
    sort_order: int = 0,
) -> Habit:
    """Create via the service with the clock pinned to `created` (so created_at is that day)."""
    freeze(created)
    return HabitsService(db).create(
        schemas.HabitCreate(
            name=name, cadence=cadence, target_per_week=target, sort_order=sort_order
        )
    )


def check_all(svc: HabitsService, habit_id: int, days: list[str]) -> None:
    for day in days:
        svc.check(habit_id, day)


def streak_of(svc: HabitsService, habit_id: int) -> schemas.StreakInfo:
    return next(s for s in svc.streaks() if s.habit_id == habit_id)


def item_of(svc: HabitsService, habit_id: int, day: str | None = None) -> schemas.HabitTodayItem:
    return next(i for i in svc.today(day).items if i.habit.id == habit_id)


# --- daily streaks -------------------------------------------------------------------


def test_daily_streak_with_gap(db: Session, freeze: Freeze) -> None:
    svc = HabitsService(db)
    h = make_habit(db, freeze, "Read")
    freeze(WED)
    check_all(svc, h.id, ["2026-10-13", "2026-10-14", "2026-10-15", "2026-10-16", "2026-10-17"])
    check_all(svc, h.id, [MON, "2026-10-20", WED])  # 2026-10-18 is the gap

    s = streak_of(svc, h.id)
    assert s.current_streak == 3
    assert s.longest_streak == 5
    assert s.last_checked_day == WED
    assert s.checks_this_week == 3
    assert item_of(svc, h.id).streak == 3


def test_open_today_does_not_break_daily_streak(db: Session, freeze: Freeze) -> None:
    svc = HabitsService(db)
    h = make_habit(db, freeze, "Read")
    freeze(WED)
    check_all(svc, h.id, ["2026-10-18", MON, "2026-10-20"])

    item = item_of(svc, h.id)
    assert item.checked is False
    assert item.streak == 3
    assert item.missed_yesterday is False
    assert item.never_miss_twice_warning is False

    assert svc.check(h.id).streak == 4
    assert streak_of(svc, h.id).current_streak == 4


def test_daily_streak_resets_after_yesterday_and_today_unchecked(
    db: Session, freeze: Freeze
) -> None:
    svc = HabitsService(db)
    h = make_habit(db, freeze, "Read")
    freeze(WED)
    check_all(svc, h.id, ["2026-10-17", "2026-10-18", MON])  # nothing on 10-20 (yesterday)

    s = streak_of(svc, h.id)
    assert (s.current_streak, s.longest_streak) == (0, 3)
    item = item_of(svc, h.id)
    assert item.missed_yesterday is True
    assert item.never_miss_twice_warning is True


def test_never_miss_twice_daily(db: Session, freeze: Freeze) -> None:
    svc = HabitsService(db)
    h = make_habit(db, freeze, "Up by 08:00")
    freeze(WED)

    item = item_of(svc, h.id)
    assert item.missed_yesterday is True and item.never_miss_twice_warning is True
    assert svc.never_miss_twice_flags() == [h.id]

    checked = svc.check(h.id)
    assert checked.missed_yesterday is True  # still true: the miss happened
    assert checked.never_miss_twice_warning is False  # but the second miss was avoided
    assert svc.never_miss_twice_flags() == []


def test_missed_yesterday_requires_habit_to_have_existed(db: Session, freeze: Freeze) -> None:
    svc = HabitsService(db)
    today_habit = make_habit(db, freeze, "New today", created=WED)
    yesterday_habit = make_habit(db, freeze, "New yesterday", created="2026-10-20")
    freeze(WED)

    assert item_of(svc, today_habit.id).missed_yesterday is False
    assert item_of(svc, today_habit.id).never_miss_twice_warning is False
    assert item_of(svc, yesterday_habit.id).missed_yesterday is True
    assert svc.never_miss_twice_flags() == [yesterday_habit.id]


def test_today_with_explicit_past_day_key(db: Session, freeze: Freeze) -> None:
    svc = HabitsService(db)
    h = make_habit(db, freeze, "Read")
    freeze(WED)
    check_all(svc, h.id, ["2026-10-13", "2026-10-14"])

    view = svc.today("2026-10-14")
    assert view.day_key == "2026-10-14"
    assert (view.checked, view.total) == (1, 1)
    assert view.items[0].streak == 2


# --- weekly-target streaks --------------------------------------------------------------


def test_weekly_target_streak_counts_weeks_that_met_target(db: Session, freeze: Freeze) -> None:
    svc = HabitsService(db)
    h = make_habit(db, freeze, "Exercise", target=5)  # daily cadence, 5/week → weekly maths
    freeze(FRI)
    # week 40 met, week 41 missed (3/5), week 42 met, week 43 (current) open with 2 so far
    check_all(svc, h.id, ["2026-09-28", "2026-09-29", "2026-09-30", "2026-10-01", "2026-10-02"])
    check_all(svc, h.id, ["2026-10-05", "2026-10-06", "2026-10-07"])
    check_all(svc, h.id, ["2026-10-12", "2026-10-13", "2026-10-14", "2026-10-15", "2026-10-16"])
    check_all(svc, h.id, [MON, "2026-10-20"])

    s = streak_of(svc, h.id)
    assert (s.current_streak, s.longest_streak, s.checks_this_week) == (1, 1, 2)
    assert item_of(svc, h.id).missed_yesterday is False

    check_all(svc, h.id, [WED, THU, FRI])  # current week now meets the target
    s = streak_of(svc, h.id)
    assert (s.current_streak, s.longest_streak, s.checks_this_week) == (2, 2, 5)
    assert item_of(svc, h.id).streak == 2


def test_weekly_cadence_habit_uses_week_streak(db: Session, freeze: Freeze) -> None:
    svc = HabitsService(db)
    h = make_habit(db, freeze, "Weekly review", cadence=HabitCadence.WEEKLY, target=1)
    freeze(SUN)
    check_all(svc, h.id, ["2026-10-06", "2026-10-13"])  # weeks 41 and 42

    s = streak_of(svc, h.id)
    assert (s.current_streak, s.longest_streak, s.checks_this_week) == (2, 2, 0)
    item = item_of(svc, h.id)
    assert item.missed_yesterday is False
    # Sunday, target 1, one day left: it must happen today → warn
    assert item.never_miss_twice_warning is True


def test_weekly_target_warning_maths(db: Session, freeze: Freeze) -> None:
    svc = HabitsService(db)
    h = make_habit(db, freeze, "Exercise", target=5)
    freeze(THU)  # 4 days left including today

    assert item_of(svc, h.id).never_miss_twice_warning is True  # need 5 > 4
    assert svc.never_miss_twice_flags() == [h.id]

    svc.check(h.id, MON)  # need 4, 4 days left → only if every remaining day is checked → warn
    assert item_of(svc, h.id).never_miss_twice_warning is True
    svc.check(h.id, "2026-10-20")  # need 3, 4 days left → one spare day → no warning
    assert item_of(svc, h.id).never_miss_twice_warning is False
    svc.uncheck(h.id, "2026-10-20")

    svc.uncheck(h.id, MON)
    assert svc.check(h.id).never_miss_twice_warning is False  # today checked → never warn

    freeze(MON)  # Monday with nothing done: 7 days left, need 5 → no warning
    assert item_of(svc, h.id).never_miss_twice_warning is False


# --- heatmap ------------------------------------------------------------------------------


def test_heatmap_range_and_rate(db: Session, freeze: Freeze) -> None:
    svc = HabitsService(db)
    h = make_habit(db, freeze, "Read", created="2026-10-16")
    freeze(WED)
    check_all(svc, h.id, ["2026-10-13", "2026-10-16", "2026-10-18", WED])

    hm = svc.heatmap(h.id, weeks=2)
    assert hm.habit_id == h.id and hm.weeks == 2
    assert hm.cells[0].day_key == "2026-10-12"  # Monday of the week before this one
    assert hm.cells[-1].day_key == WED
    assert len(hm.cells) == 10
    assert {c.day_key for c in hm.cells if c.checked} == {
        "2026-10-13",
        "2026-10-16",
        "2026-10-18",
        WED,
    }
    # eligible days are 10-16..10-21 (6); 3 of them checked; the 10-13 check predates creation
    assert hm.completion_rate == pytest.approx(0.5)

    one = svc.heatmap(h.id, weeks=1)
    assert [c.day_key for c in one.cells] == [MON, "2026-10-20", WED]
    assert one.completion_rate == pytest.approx(1 / 3)

    assert svc.heatmap(h.id, weeks=0).weeks == 1  # clamped


def test_heatmap_rate_is_zero_without_eligible_days(db: Session, freeze: Freeze) -> None:
    svc = HabitsService(db)
    fresh = make_habit(db, freeze, "Fresh", created=WED)
    future = make_habit(db, freeze, "Future", created=THU)
    freeze(WED)
    assert svc.heatmap(fresh.id).completion_rate == 0.0
    assert svc.heatmap(future.id).completion_rate == 0.0
    assert len(svc.heatmap(fresh.id).cells) == 25 * 7 + 3  # 26 weeks back to Monday, to Wednesday


# --- check / uncheck ------------------------------------------------------------------------


def test_check_is_idempotent_and_publishes_once(db: Session, freeze: Freeze) -> None:
    svc = HabitsService(db)
    h = make_habit(db, freeze, "Read")
    freeze(WED)

    first = svc.check(h.id)
    second = svc.check(h.id)
    assert first.checked is True and second.checked is True
    assert db.scalars(select(HabitCheck).where(HabitCheck.habit_id == h.id)).all().__len__() == 1
    checked_events = [e for e in bus.published if isinstance(e, HabitChecked)]
    assert len(checked_events) == 1
    assert (checked_events[0].habit_id, checked_events[0].day_key) == (h.id, WED)


def test_uncheck_publishes_and_is_a_noop_when_unchecked(db: Session, freeze: Freeze) -> None:
    svc = HabitsService(db)
    h = make_habit(db, freeze, "Read")
    freeze(WED)
    svc.check(h.id)

    item = svc.uncheck(h.id)
    assert item.checked is False
    unchecked = [e for e in bus.published if isinstance(e, HabitUnchecked)]
    assert len(unchecked) == 1 and unchecked[0].day_key == WED

    again = svc.uncheck(h.id)
    assert again.checked is False
    assert len([e for e in bus.published if isinstance(e, HabitUnchecked)]) == 1
    assert db.scalars(select(HabitCheck)).all() == []


def test_check_rejects_malformed_day_key(db: Session, freeze: Freeze) -> None:
    svc = HabitsService(db)
    h = make_habit(db, freeze, "Read")
    with pytest.raises(ValueError):
        svc.check(h.id, "2026-13-45")
    assert bus.published == []


# --- today / counts / flags -----------------------------------------------------------------


def test_today_orders_by_sort_order_then_id_and_counts(db: Session, freeze: Freeze) -> None:
    svc = HabitsService(db)
    c = make_habit(db, freeze, "C", sort_order=2)
    a = make_habit(db, freeze, "A", sort_order=1)
    b = make_habit(db, freeze, "B", sort_order=1)
    freeze(WED)
    svc.check(a.id)

    view = svc.today()
    assert view.day_key == WED
    assert [i.habit.id for i in view.items] == [a.id, b.id, c.id]
    assert (view.checked, view.total) == (1, 3)


def test_checked_count_counts_active_habits_only(db: Session, freeze: Freeze) -> None:
    svc = HabitsService(db)
    assert svc.checked_count(WED) == (0, 0)
    a = make_habit(db, freeze, "A")
    make_habit(db, freeze, "B")
    gone = make_habit(db, freeze, "Gone")
    freeze(WED)
    svc.check(a.id)
    svc.check(gone.id)
    svc.archive(gone.id)

    assert svc.checked_count(WED) == (1, 2)
    assert svc.checked_count(MON) == (0, 2)


def test_streaks_only_cover_active_habits(db: Session, freeze: Freeze) -> None:
    svc = HabitsService(db)
    a = make_habit(db, freeze, "A")
    gone = make_habit(db, freeze, "Gone")
    freeze(WED)
    svc.archive(gone.id)
    assert [s.habit_id for s in svc.streaks()] == [a.id]
    assert streak_of(svc, a.id).last_checked_day is None


# --- CRUD -------------------------------------------------------------------------------------


def test_update_fields_and_reactivation(db: Session, freeze: Freeze) -> None:
    svc = HabitsService(db)
    h = make_habit(db, freeze, "Exercise", target=5)
    freeze(WED)

    updated = svc.update(
        h.id, schemas.HabitUpdate(name="Gym", description="3 sets", target_per_week=3)
    )
    assert (updated.name, updated.description, updated.target_per_week) == ("Gym", "3 sets", 3)
    assert updated.cadence == HabitCadence.DAILY  # untouched

    paused = svc.update(h.id, schemas.HabitUpdate(active=False))
    assert paused.active is False and paused.archived_at is not None
    assert svc.list_habits() == []

    revived = svc.update(h.id, schemas.HabitUpdate(active=True))
    assert revived.active is True and revived.archived_at is None
    assert [x.id for x in svc.list_habits()] == [h.id]


def test_archive_hides_habit_and_is_idempotent(db: Session, freeze: Freeze) -> None:
    svc = HabitsService(db)
    h = make_habit(db, freeze, "Read")
    freeze(WED)
    svc.check(h.id)

    svc.archive(h.id)
    assert h.active is False and h.archived_at is not None
    first_stamp = h.archived_at
    assert svc.list_habits() == []
    assert [x.id for x in svc.list_habits(include_inactive=True)] == [h.id]
    assert svc.today().items == []

    svc.archive(h.id)
    assert h.archived_at == first_stamp
    # history is kept
    assert db.scalars(select(HabitCheck).where(HabitCheck.habit_id == h.id)).one().day_key == WED


def test_duplicate_name_raises_conflict_and_leaves_session_usable(
    db: Session, freeze: Freeze
) -> None:
    svc = HabitsService(db)
    make_habit(db, freeze, "Read")
    with pytest.raises(HabitConflictError):
        svc.create(schemas.HabitCreate(name="Read"))
    other = svc.create(schemas.HabitCreate(name="Write"))
    with pytest.raises(HabitConflictError):
        svc.update(other.id, schemas.HabitUpdate(name="Read"))
    assert [h.name for h in svc.list_habits()] == ["Read", "Write"]


def test_unknown_ids_raise_not_found(db: Session) -> None:
    svc = HabitsService(db)
    with pytest.raises(HabitNotFoundError):
        svc.get(999)
    with pytest.raises(HabitNotFoundError):
        svc.update(999, schemas.HabitUpdate(name="x"))
    with pytest.raises(HabitNotFoundError):
        svc.archive(999)
    with pytest.raises(HabitNotFoundError):
        svc.check(999)
    with pytest.raises(HabitNotFoundError):
        svc.uncheck(999)
    with pytest.raises(HabitNotFoundError):
        svc.heatmap(999)
    assert bus.published == []
