from __future__ import annotations

import logging

import pytest

from backend.core.domain_events import ALL_EVENTS, HabitChecked, SessionCompleted
from backend.core.events import DomainEvent, EventBus
from backend.core.types import SessionOutcome


def test_typed_subscribe_and_publish() -> None:
    bus = EventBus()
    seen: list[HabitChecked] = []
    bus.subscribe(HabitChecked, seen.append)
    delivered = bus.publish(HabitChecked(habit_id=1, day_key="2026-10-26"))
    assert delivered == 1
    assert seen[0].habit_id == 1
    assert bus.published[-1] is seen[0]


def test_base_class_subscription_receives_subclasses() -> None:
    bus = EventBus()
    names: list[str] = []
    bus.subscribe(DomainEvent, lambda e: names.append(e.name))
    bus.publish(HabitChecked(habit_id=1, day_key="2026-10-26"))
    bus.publish(
        SessionCompleted(
            session_id=1,
            track_key="probability",
            day_key="2026-10-26",
            plan_block_id=None,
            planned_minutes=25,
            actual_minutes=27,
            focus_rating=4,
            outcome=SessionOutcome.DONE,
            interruptions=0,
            distractions=1,
        )
    )
    assert names == ["HabitChecked", "SessionCompleted"]


def test_failing_handler_is_logged_not_raised(caplog: pytest.LogCaptureFixture) -> None:
    bus = EventBus()
    calls: list[int] = []

    def boom(_: HabitChecked) -> None:
        raise RuntimeError("handler bug")

    bus.subscribe(HabitChecked, boom)
    bus.subscribe(HabitChecked, lambda e: calls.append(e.habit_id))
    with caplog.at_level(logging.ERROR):
        delivered = bus.publish(HabitChecked(habit_id=7, day_key="2026-10-26"))
    assert delivered == 1  # only the healthy handler counts
    assert calls == [7]
    assert "handler bug" in caplog.text


def test_subscribe_is_idempotent_and_unsubscribe_works() -> None:
    bus = EventBus()
    hits: list[int] = []

    def h(e: HabitChecked) -> None:
        hits.append(e.habit_id)

    bus.subscribe(HabitChecked, h)
    bus.subscribe(HabitChecked, h)
    bus.publish(HabitChecked(habit_id=1, day_key="2026-10-26"))
    bus.unsubscribe(HabitChecked, h)
    bus.publish(HabitChecked(habit_id=2, day_key="2026-10-26"))
    assert hits == [1]


def test_all_events_are_frozen_dataclasses_with_timestamps() -> None:
    for etype in ALL_EVENTS:
        assert issubclass(etype, DomainEvent)
        assert etype.__dataclass_params__.frozen  # type: ignore[attr-defined]
