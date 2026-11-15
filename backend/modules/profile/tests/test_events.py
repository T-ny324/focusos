from __future__ import annotations

from collections.abc import Callable

import pytest
from sqlalchemy.orm import Session

from backend.core.domain_events import DayShutdown, TutorSessionEnded
from backend.core.events import bus
from backend.core.prefs import PrefsService
from backend.modules.profile import events, schemas
from backend.modules.profile.enums import SnapshotTrigger
from backend.modules.profile.service import ProfileService, register_events
from backend.modules.profile.tests.conftest import FakeClock

Maker = Callable[..., list[schemas.StatAttributeOut]]


def shutdown(day: str) -> DayShutdown:
    return DayShutdown(day_key=day, rating=3, lesson="x", top3_tomorrow=())


def triggers(db: Session) -> list[SnapshotTrigger]:
    db.expire_all()
    return [s.trigger for s in reversed(ProfileService(db).list_snapshots())]


def test_service_register_events_delegates(
    db: Session, make_attrs: Maker, clock: FakeClock
) -> None:
    make_attrs(3)
    register_events(bus)
    bus.publish(shutdown(clock.today()))
    assert triggers(db) == [SnapshotTrigger.WEEKLY]


def test_day_shutdown_weekly_once_per_week(
    db: Session, make_attrs: Maker, clock: FakeClock
) -> None:
    make_attrs(3)
    events.register_events(bus)
    bus.publish(shutdown("2026-11-11"))
    bus.publish(shutdown("2026-11-12"))
    bus.publish(shutdown("2026-11-16"))
    assert triggers(db) == [SnapshotTrigger.WEEKLY, SnapshotTrigger.WEEKLY]


def test_tutor_session_snapshot(db: Session, make_attrs: Maker, clock: FakeClock) -> None:
    make_attrs(3)
    events.register_events(bus)
    bus.publish(TutorSessionEnded(session_id=1, day_key="2026-11-11", attempts=0))
    assert triggers(db) == []
    bus.publish(TutorSessionEnded(session_id=1, day_key="2026-11-11", attempts=3))
    bus.publish(TutorSessionEnded(session_id=2, day_key="2026-11-11", attempts=3))
    assert triggers(db) == [SnapshotTrigger.TUTOR_SESSION]
    # same day: shutdown adds no second automatic snapshot
    bus.publish(shutdown("2026-11-11"))
    assert triggers(db) == [SnapshotTrigger.TUTOR_SESSION]


def test_tutor_session_pref_off(db: Session, make_attrs: Maker, clock: FakeClock) -> None:
    make_attrs(3)
    PrefsService(db).set("stats_snapshot_on_tutor_session", False)
    events.register_events(bus)
    bus.publish(TutorSessionEnded(session_id=1, day_key="2026-11-11", attempts=5))
    assert triggers(db) == []


def test_handler_failure_never_raises(
    db: Session, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def boom(*_a: object, **_k: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(ProfileService, "auto_snapshot", boom)
    events.on_day_shutdown(shutdown("2026-11-11"))
    events.on_tutor_session_ended(TutorSessionEnded(session_id=1, day_key="2026-11-11", attempts=2))
    events.register_events(bus)
    bus.publish(shutdown("2026-11-11"))
    assert "stats snapshot failed" in caplog.text
