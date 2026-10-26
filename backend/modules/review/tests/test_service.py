"""Service-level tests for the review module (bare `db` session)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.core.domain_events import DayShutdown, MorningPlanDone
from backend.core.events import bus
from backend.modules.review import schemas, service
from backend.modules.review.models import DayReview
from backend.modules.review.service import ReviewService, clean_items

TODAY = "2026-10-26"
YESTERDAY = "2026-10-25"


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "today_key", lambda: TODAY)


def _morning(top3: list[str], energy: int | None = None) -> schemas.MorningPlanRequest:
    return schemas.MorningPlanRequest(top3=top3, energy=energy)


def _shutdown(
    rating: int = 4,
    lesson: str = "Start before I feel ready",
    top3_tomorrow: list[str] | None = None,
    notes: str | None = None,
) -> schemas.ShutdownRequest:
    return schemas.ShutdownRequest(
        rating=rating, lesson=lesson, top3_tomorrow=top3_tomorrow or [], notes=notes
    )


def _count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(DayReview)) or 0


# --- day_review -------------------------------------------------------------------


def test_day_review_creates_today_once(db: Session) -> None:
    first = ReviewService(db).day_review()
    assert first.day_key == TODAY
    assert first.top3 == [] and first.top3_tomorrow == []
    assert first.morning_done_at is None and first.shutdown_at is None
    assert first.energy is None and first.rating is None and first.lesson is None
    assert first.notes is None
    second = ReviewService(db).day_review()
    assert second == first
    assert _count(db) == 1


def test_day_review_explicit_day_key(db: Session) -> None:
    out = ReviewService(db).day_review("2026-10-20")
    assert out.day_key == "2026-10-20"
    assert db.get(DayReview, TODAY) is None
    assert _count(db) == 1


def test_day_review_rejects_bad_day_key(db: Session) -> None:
    with pytest.raises(ValueError):
        ReviewService(db).day_review("not-a-date")
    with pytest.raises(ValueError):
        ReviewService(db).day_review("2026-13-45")
    assert _count(db) == 0


def test_day_review_prefills_top3_from_yesterday(db: Session) -> None:
    svc = ReviewService(db)
    svc.shutdown(_shutdown(top3_tomorrow=["Apply to Jane Street", "3 probability Qs"]), YESTERDAY)
    today = svc.day_review()
    assert today.top3 == ["Apply to Jane Street", "3 probability Qs"]
    assert today.morning_done_at is None  # a draft, not a completed morning plan
    assert today.energy is None


def test_day_review_no_prefill_when_yesterday_empty_or_missing(db: Session) -> None:
    svc = ReviewService(db)
    assert svc.day_review("2026-10-10").top3 == []  # no row for 2026-10-09
    svc.shutdown(_shutdown(top3_tomorrow=[]), YESTERDAY)
    assert svc.day_review(TODAY).top3 == []


def test_prefill_only_on_create_never_overwrites(db: Session) -> None:
    svc = ReviewService(db)
    assert svc.day_review(TODAY).top3 == []
    svc.shutdown(_shutdown(top3_tomorrow=["late plan"]), YESTERDAY)
    assert svc.day_review(TODAY).top3 == []


# --- morning_plan -----------------------------------------------------------------


def test_morning_plan_cleans_sets_timestamp_and_publishes(db: Session) -> None:
    out = ReviewService(db).morning_plan(
        _morning(["  Mock interview ", "", "LeetCode x2"], energy=3)
    )
    assert out.top3 == ["Mock interview", "LeetCode x2"]
    assert out.energy == 3
    assert out.morning_done_at is not None
    assert out.shutdown_at is None
    assert [type(e) for e in bus.published] == [MorningPlanDone]
    event = bus.published[0]
    assert isinstance(event, MorningPlanDone)
    assert event.day_key == TODAY
    assert event.top3 == ("Mock interview", "LeetCode x2")


def test_morning_plan_resubmit_replaces_and_updates_timestamp(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    t1 = datetime(2026, 10, 26, 8, 0, tzinfo=UTC)
    t2 = datetime(2026, 10, 26, 8, 5, tzinfo=UTC)
    monkeypatch.setattr(service, "now_utc", lambda: t1)
    first = ReviewService(db).morning_plan(_morning(["a", "b", "c"], energy=4))
    assert first.morning_done_at == t1
    monkeypatch.setattr(service, "now_utc", lambda: t2)
    second = ReviewService(db).morning_plan(_morning(["only this"]))
    assert second.top3 == ["only this"]
    assert second.energy is None  # replaced, not merged
    assert second.morning_done_at == t2
    assert _count(db) == 1
    row = db.get(DayReview, TODAY)
    assert row is not None and row.updated_at == t2
    assert [type(e) for e in bus.published] == [MorningPlanDone, MorningPlanDone]


def test_morning_plan_request_validation() -> None:
    with pytest.raises(ValidationError):
        schemas.MorningPlanRequest(top3=["1", "2", "3", "4"])
    with pytest.raises(ValidationError):
        schemas.MorningPlanRequest(top3=["1"], energy=6)
    with pytest.raises(ValidationError):
        schemas.MorningPlanRequest(top3=["1"], energy=0)


def test_morning_plan_explicit_day_key(db: Session) -> None:
    out = ReviewService(db).morning_plan(_morning(["x"]), "2026-10-20")
    assert out.day_key == "2026-10-20"
    assert db.get(DayReview, TODAY) is None


# --- shutdown ---------------------------------------------------------------------


def test_shutdown_sets_fields_publishes_then_backs_up_once(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    order: list[str] = []
    bus.subscribe(DayShutdown, lambda _e: order.append("event"))
    monkeypatch.setattr(service, "backup_now", lambda: order.append("backup"))
    ReviewService(db).morning_plan(_morning(["a"]))
    out = ReviewService(db).shutdown(
        _shutdown(5, "  Ship before polishing  ", [" Tomorrow A ", "", "Tomorrow B"], "  felt ok ")
    )
    assert out.rating == 5
    assert out.lesson == "Ship before polishing"
    assert out.top3_tomorrow == ["Tomorrow A", "Tomorrow B"]
    assert out.notes == "felt ok"
    assert out.shutdown_at is not None
    assert out.top3 == ["a"]  # morning data untouched
    assert order == ["event", "backup"]  # published first, then backed up, exactly once
    assert [type(e) for e in bus.published] == [MorningPlanDone, DayShutdown]
    event = bus.published[1]
    assert isinstance(event, DayShutdown)
    assert event.day_key == TODAY
    assert event.rating == 5
    assert event.lesson == "Ship before polishing"
    assert event.top3_tomorrow == ("Tomorrow A", "Tomorrow B")


def test_shutdown_backup_failure_is_swallowed(
    db: Session, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    calls: list[int] = []

    def boom() -> None:
        calls.append(1)
        raise RuntimeError("disk full")

    monkeypatch.setattr(service, "backup_now", boom)
    with caplog.at_level(logging.ERROR):
        out = ReviewService(db).shutdown(_shutdown())
    assert out.shutdown_at is not None
    assert calls == [1]
    assert "backup failed" in caplog.text
    assert "disk full" in caplog.text
    assert [type(e) for e in bus.published] == [DayShutdown]  # committed + published first
    row = db.get(DayReview, TODAY)
    assert row is not None and row.rating == 4


def test_shutdown_real_backup_is_a_noop_on_memory_db(db: Session) -> None:
    # No monkeypatch: backup_now() returns None for the in-memory test DB and must not raise.
    out = ReviewService(db).shutdown(_shutdown())
    assert out.shutdown_at is not None


def test_shutdown_resubmit_replaces(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []
    monkeypatch.setattr(service, "backup_now", lambda: calls.append(1))
    svc = ReviewService(db)
    svc.shutdown(_shutdown(2, "first", ["x"], "n1"))
    out = svc.shutdown(_shutdown(4, "second", ["y", "z"]))
    assert (out.rating, out.lesson, out.top3_tomorrow, out.notes) == (4, "second", ["y", "z"], None)
    assert _count(db) == 1
    assert calls == [1, 1]
    assert [type(e) for e in bus.published] == [DayShutdown, DayShutdown]


def test_shutdown_requires_non_blank_lesson(db: Session) -> None:
    with pytest.raises(ValidationError):
        schemas.ShutdownRequest(rating=3, lesson="", top3_tomorrow=[])
    with pytest.raises(ValueError, match="lesson"):
        ReviewService(db).shutdown(_shutdown(lesson="   "))
    assert _count(db) == 0
    assert bus.published == []


def test_shutdown_request_validation() -> None:
    with pytest.raises(ValidationError):
        schemas.ShutdownRequest(rating=0, lesson="l", top3_tomorrow=[])
    with pytest.raises(ValidationError):
        schemas.ShutdownRequest(rating=6, lesson="l", top3_tomorrow=[])
    with pytest.raises(ValidationError):
        schemas.ShutdownRequest(rating=3, lesson="l", top3_tomorrow=["1", "2", "3", "4"])


# --- recent -----------------------------------------------------------------------


def test_recent_window_newest_first(db: Session) -> None:
    svc = ReviewService(db)
    for key in ("2026-10-12", "2026-10-13", "2026-10-20", "2026-10-25", "2026-10-26", "2026-10-27"):
        svc.day_review(key)
    keys = [r.day_key for r in svc.recent(14)]
    # 14 days ending today = 2026-10-13 .. 2026-10-26; 10-12 is too old, 10-27 is in the future
    assert keys == ["2026-10-26", "2026-10-25", "2026-10-20", "2026-10-13"]
    assert [r.day_key for r in svc.recent(1)] == ["2026-10-26"]
    assert [r.day_key for r in svc.recent(2)] == ["2026-10-26", "2026-10-25"]
    assert svc.recent(0) == []


def test_recent_only_existing_rows(db: Session) -> None:
    assert ReviewService(db).recent() == []
    ReviewService(db).day_review("2026-10-24")
    assert [r.day_key for r in ReviewService(db).recent()] == ["2026-10-24"]
    assert _count(db) == 1


# --- output shape / helpers -------------------------------------------------------


def test_out_lists_never_null() -> None:
    # Column defaults only apply at INSERT; a transient row has None in the list columns.
    out = service._to_out(DayReview(day_key=TODAY))
    assert out.top3 == [] and out.top3_tomorrow == []
    assert out.energy is None and out.rating is None and out.lesson is None


def test_clean_items() -> None:
    assert clean_items(["  a ", "", "   ", "b"]) == ["a", "b"]
    assert clean_items([]) == []


# --- M3 stays NotImplemented ------------------------------------------------------


def test_weekly_review_is_m3(db: Session) -> None:
    with pytest.raises(NotImplementedError, match="M3"):
        ReviewService(db).weekly_summary()
    with pytest.raises(NotImplementedError, match="M3"):
        ReviewService(db).complete_weekly(schemas.WeeklyTargetsRequest())
