"""Tests added after the 2026-11-15 review: window boundary, rollover, 10 axes, fallback-only,
case-insensitive learning-track refs, and history names."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from backend.core.clock import day_key_for
from backend.core.domain_events import DayShutdown
from backend.core.events import bus
from backend.core.types import QuestionKind, QuestionOutcome
from backend.modules.practice.schemas import QuestionCreate
from backend.modules.practice.service import PracticeService
from backend.modules.profile import schemas
from backend.modules.profile.enums import SnapshotTrigger, StatSourceKind
from backend.modules.profile.events import register_events
from backend.modules.profile.service import AttributeLimitError, ProfileService
from backend.modules.profile.tests.conftest import FakeClock, self_source
from backend.modules.tutor.enums import TutorSessionMode
from backend.modules.tutor.schemas import AttemptCreate, TrackCreate
from backend.modules.tutor.service import TutorService

MakeAttrs = Callable[..., list[schemas.StatAttributeOut]]


def _attr(key: str, *sources: schemas.StatSourceIn) -> schemas.StatAttributeCreate:
    return schemas.StatAttributeCreate(key=key, name=key.upper(), sources=list(sources))


def _practice(kind: StatSourceKind, ref: str, **extra: object) -> schemas.StatSourceIn:
    return schemas.StatSourceIn.model_validate({"kind": kind, "ref": ref, **extra})


def test_practice_window_is_exactly_window_days_including_today(
    db: Session, clock: FakeClock
) -> None:
    practice = PracticeService(db)
    for days_ago, outcome in (
        (0, QuestionOutcome.SOLVED),
        (89, QuestionOutcome.SOLVED),
        (90, QuestionOutcome.FAILED),
        (91, QuestionOutcome.FAILED),
    ):
        practice.log_question(
            QuestionCreate(
                kind=QuestionKind.LEETCODE,
                source="t",
                outcome=outcome,
                logged_at=clock.now - timedelta(days=days_ago),
            )
        )
    svc = ProfileService(db)
    svc.create_attribute(_attr("lc", _practice(StatSourceKind.TRACK_PRACTICE, "leetcode")))
    svc.create_attribute(
        _attr("lc1", _practice(StatSourceKind.TRACK_PRACTICE, "leetcode", window_days=1))
    )
    axes = {a.attribute_key: a for a in svc.skill_radar()}
    assert axes["lc"].score == 100.0 and axes["lc"].sources[0].n == 2  # today and today-89 only
    assert "2/2 solved in 90 d" in axes["lc"].basis
    assert axes["lc1"].sources[0].n == 1  # window 1 = today only


def test_weekly_handler_uses_the_0400_rollover_day(
    db: Session, clock: FakeClock, make_attrs: MakeAttrs
) -> None:
    make_attrs(3)
    register_events(bus)
    sunday_late = day_key_for(datetime(2026, 11, 16, 2, 0, tzinfo=UTC))  # Monday 02:00 UTC
    assert sunday_late == "2026-11-15"  # still Sunday in FocusOS
    bus.publish(DayShutdown(day_key=sunday_late, rating=3, lesson="l", top3_tomorrow=()))
    monday = day_key_for(datetime(2026, 11, 16, 9, 0, tzinfo=UTC))
    bus.publish(DayShutdown(day_key=monday, rating=3, lesson="l", top3_tomorrow=()))
    snaps = ProfileService(db).list_snapshots()
    assert sorted(s.day_key for s in snaps) == ["2026-11-15", "2026-11-16"]  # two ISO weeks
    assert {s.trigger for s in snaps} == {SnapshotTrigger.WEEKLY}
    bus.publish(DayShutdown(day_key="2026-11-17", rating=3, lesson="l", top3_tomorrow=()))
    assert len(ProfileService(db).list_snapshots()) == 2  # same week as Monday: nothing new


def test_snapshot_with_ten_axes_and_the_eleventh_blocked(
    db: Session, clock: FakeClock, make_attrs: MakeAttrs
) -> None:
    make_attrs(10)
    svc = ProfileService(db)
    snap = svc.take_snapshot(label="full")
    assert [v.attribute_key for v in snap.values] == [f"a{i}" for i in range(1, 11)]
    assert [v.score for v in snap.values] == [float(10 * i) for i in range(1, 11)]
    with pytest.raises(AttributeLimitError):
        svc.create_attribute(_attr("a11"))


def test_fallback_only_attribute_scores_from_its_fallback(db: Session, clock: FakeClock) -> None:
    svc = ProfileService(db)
    svc.create_attribute(
        _attr("w", schemas.StatSourceIn(kind=StatSourceKind.SELF_RATING, value=40, fallback=True))
    )
    axis = svc.skill_radar()[0]
    assert axis.score == 40.0 and axis.confidence == 0.3 and axis.sources[0].used
    assert "self-rated 40/100 on " + clock.today() in axis.basis


def test_tutor_track_ref_is_case_insensitive_and_stored_canonically(
    db: Session, clock: FakeClock
) -> None:
    tutor = TutorService(db)
    tutor.add_track(TrackCreate(name="Probability"))
    tutor.add_topic("Probability", "Bayes")
    sid = tutor.start_session(TutorSessionMode.DRILL_PROB, "g").id
    tutor.log_attempt(
        AttemptCreate.model_validate(
            {
                "session_id": sid,
                "track": "Probability",
                "topic": "Bayes",
                "item": "x",
                "result": "correct",
                "target_seconds": 60,
            }
        )
    )
    svc = ProfileService(db)
    out = svc.create_attribute(_attr("p", _practice(StatSourceKind.TUTOR_TRACK, "PROBABILITY")))
    assert out.sources[0].ref == "probability"
    axis = svc.skill_radar()[0]
    assert axis.score == 25.0 and "probability: 1/1 topics seen" in axis.basis
    with pytest.raises(ValueError, match="unknown learning track"):
        svc.create_attribute(_attr("bad", _practice(StatSourceKind.TUTOR_TRACK, "maths")))


def test_history_points_carry_the_name_at_snapshot_time(
    db: Session, clock: FakeClock, make_attrs: MakeAttrs
) -> None:
    make_attrs(3)
    svc = ProfileService(db)
    svc.take_snapshot(label="before")
    svc.update_attribute(
        "a1",
        schemas.StatAttributeUpdate(
            name="Renamed", sort_order=1, active=True, sources=[self_source(10)]
        ),
    )
    clock.advance(hours=1)
    svc.take_snapshot(label="after")
    hist = svc.history("a1")
    assert hist.name == "Renamed"
    assert [p.attribute_name for p in hist.points] == ["Attr 1", "Renamed"]
    assert [p.label for p in hist.points] == ["before", "after"]
