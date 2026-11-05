from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from backend.core.clock import shift_day
from backend.core.domain_events import ReviewItemReviewed
from backend.core.events import bus
from backend.core.types import QuestionKind, QuestionOutcome, ReviewResult
from backend.modules.practice import schemas
from backend.modules.practice.models import ReviewItem, ReviewLog
from backend.modules.practice.service import (
    PracticeService,
    QuestionNotFoundError,
    ReviewItemNotFoundError,
)
from backend.modules.practice.tests.conftest import LogFn, at

R = ReviewResult


def failed(log: LogFn, **kw: object) -> schemas.QuestionOut:
    return log(outcome=QuestionOutcome.FAILED, logged_at=at("2026-10-26"), **kw)


def rev(svc: PracticeService, item_id: int, result: ReviewResult) -> schemas.ReviewItemOut:
    return svc.review(item_id, schemas.ReviewRequest(result=result))


def test_item_created_on_failed_and_hint_not_solved(
    svc: PracticeService, log: LogFn, frozen_now: datetime
) -> None:
    q1 = failed(log)
    q2 = log(outcome=QuestionOutcome.HINT, logged_at=at("2026-10-26"))
    q3 = log(logged_at=at("2026-10-26"))
    assert q3.review_item_id is None
    assert q1.review_item_id is not None and q2.review_item_id is not None
    items = svc.due_reviews("2026-10-27")
    assert len(items) == 2
    first = items[0]
    assert (first.ease, first.interval_days, first.reps, first.lapses) == (2.5, 1, 0, 0)
    assert first.due_day == "2026-10-27"
    assert first.last_result is None
    assert svc.due_reviews("2026-10-26") == []


def test_put_creates_item_never_deletes(svc: PracticeService, log: LogFn) -> None:
    q = log(logged_at=at("2026-10-26"))
    body = schemas.QuestionCreate(kind=q.kind, source=q.source, outcome=QuestionOutcome.FAILED)
    out = svc.update_question(q.id, body)
    assert out.review_item_id is not None
    again = svc.update_question(q.id, body)
    assert again.review_item_id == out.review_item_id
    solved = svc.update_question(q.id, body.model_copy(update={"outcome": QuestionOutcome.SOLVED}))
    assert solved.review_item_id == out.review_item_id
    assert svc.queue_summary().total_items == 1


def test_enqueue_idempotent_and_unknown(svc: PracticeService, log: LogFn) -> None:
    q = log(logged_at=at("2026-10-26"))
    a = svc.enqueue(q.id)
    b = svc.enqueue(q.id)
    assert a == b
    assert a.due_day == "2026-10-27"
    assert svc.queue_summary().total_items == 1
    with pytest.raises(QuestionNotFoundError):
        svc.enqueue(999)


def test_dequeue(svc: PracticeService, log: LogFn) -> None:
    q = failed(log)
    assert q.review_item_id is not None
    svc.dequeue(q.review_item_id)
    assert svc.list_questions()[0].review_item_id is None
    assert svc.queue_summary().total_items == 0
    with pytest.raises(ReviewItemNotFoundError):
        svc.dequeue(q.review_item_id)


def test_sm2_each_result(svc: PracticeService, log: LogFn, frozen_now: datetime) -> None:
    expected = {R.AGAIN: 2.5, R.HARD: 2.36, R.GOOD: 2.5, R.EASY: 2.6}
    for result, ease in expected.items():
        q = failed(log)
        assert q.review_item_id is not None
        out = rev(svc, q.review_item_id, result)
        assert out.ease == pytest.approx(ease)
        assert out.last_result == result
        assert out.last_reviewed_day == "2026-10-26"
        if result == R.AGAIN:
            assert (out.reps, out.lapses, out.interval_days) == (0, 1, 1)
        else:
            assert (out.reps, out.lapses, out.interval_days) == (1, 0, 1)
        assert out.due_day == "2026-10-27"


def test_sm2_progression_and_lapse(svc: PracticeService, log: LogFn, frozen_now: datetime) -> None:
    q = failed(log)
    assert q.review_item_id is not None
    iid = q.review_item_id
    assert rev(svc, iid, R.GOOD).interval_days == 1
    out = rev(svc, iid, R.GOOD)
    assert out.interval_days == 6 and out.due_day == "2026-11-01"
    out = rev(svc, iid, R.GOOD)
    assert out.interval_days == 15 and out.reps == 3  # round(6 * 2.5)
    out = rev(svc, iid, R.AGAIN)
    assert (out.reps, out.interval_days, out.lapses) == (0, 1, 1)
    assert out.ease == 2.5  # again leaves ease untouched
    assert rev(svc, iid, R.GOOD).interval_days == 1  # reps restarts


def test_ease_floor(svc: PracticeService, log: LogFn, frozen_now: datetime) -> None:
    q = failed(log)
    assert q.review_item_id is not None
    for _ in range(12):
        out = rev(svc, q.review_item_id, R.HARD)
    assert out.ease == 1.3
    for _ in range(3):
        out = rev(svc, q.review_item_id, R.AGAIN)
    assert out.ease == 1.3
    assert out.lapses == 3


def test_ease_rounded_to_two_dp(svc: PracticeService, log: LogFn, frozen_now: datetime) -> None:
    q = failed(log)
    assert q.review_item_id is not None
    seen = [rev(svc, q.review_item_id, R.HARD).ease for _ in range(9)]
    assert all(e == round(e, 2) for e in seen)
    assert 1.38 in seen and seen[-1] == 1.3


def test_again_keeps_ease_resets_interval_counts_lapse(
    svc: PracticeService, log: LogFn, frozen_now: datetime
) -> None:
    q = failed(log)
    assert q.review_item_id is not None
    for _ in range(3):
        rev(svc, q.review_item_id, R.GOOD)
    out = rev(svc, q.review_item_id, R.AGAIN)
    assert (out.ease, out.interval_days, out.reps, out.lapses) == (2.5, 1, 0, 1)


def test_early_review(svc: PracticeService, log: LogFn, frozen_now: datetime) -> None:
    q = failed(log)
    assert q.review_item_id is not None
    item = svc.session.get(ReviewItem, q.review_item_id)
    assert item is not None
    item.due_day = "2026-11-01"  # due in 6 days
    item.reps = 2
    item.interval_days = 6
    svc.session.commit()
    out = rev(svc, q.review_item_id, R.GOOD)
    assert out.last_reviewed_day == "2026-10-26"
    assert out.interval_days == 15  # round(6 * 2.5)
    assert out.due_day == "2026-11-10"  # today + new interval


def test_due_day_across_rollover(svc: PracticeService, log: LogFn, frozen_now: datetime) -> None:
    # 02:30 London on the 27th (GMT) is still logical day 2026-10-26.
    q = log(outcome=QuestionOutcome.FAILED, logged_at=datetime(2026, 10, 27, 2, 30, tzinfo=UTC))
    assert q.day_key == "2026-10-26"
    assert q.review_item_id is not None
    items = svc.due_reviews("2026-10-27")
    assert [i.due_day for i in items] == ["2026-10-27"]
    assert svc.due_reviews("2026-10-26") == []


def test_reviewed_today_uses_logical_day(
    svc: PracticeService, log: LogFn, monkeypatch: pytest.MonkeyPatch
) -> None:
    q = failed(log)
    assert q.review_item_id is not None
    late = datetime(2026, 10, 27, 2, 30, tzinfo=UTC)  # 02:30 London on the 27th = logical 26th
    monkeypatch.setattr("backend.modules.practice.service.now_utc", lambda: late)
    out = rev(svc, q.review_item_id, R.GOOD)
    assert out.last_reviewed_day == "2026-10-26"
    assert svc.queue_summary().reviewed_today == 1
    after = datetime(2026, 10, 27, 4, 30, tzinfo=UTC)  # past the rollover -> logical 27th
    monkeypatch.setattr("backend.modules.practice.service.now_utc", lambda: after)
    assert svc.queue_summary().reviewed_today == 0


def test_due_reviews_bounded_statements(
    svc: PracticeService, log: LogFn, db: Session, frozen_now: datetime
) -> None:
    for _ in range(20):
        failed(log)
    svc.session.expire_all()
    count = 0

    def bump(*_a: object) -> None:
        nonlocal count
        count += 1

    engine = db.get_bind()
    event.listen(engine, "before_cursor_execute", bump)
    try:
        items = svc.due_reviews("2026-10-27")
    finally:
        event.remove(engine, "before_cursor_execute", bump)
    assert len(items) == 20
    assert all(i.question.id for i in items)
    assert count <= 3


def test_review_log_and_unknown(svc: PracticeService, log: LogFn, frozen_now: datetime) -> None:
    q = failed(log)
    assert q.review_item_id is not None
    svc.review(q.review_item_id, schemas.ReviewRequest(result=R.GOOD, time_minutes=2.5, note="ok"))
    row = svc.session.scalars(select(ReviewLog)).one()
    assert (row.result, row.time_minutes, row.note) == (R.GOOD, 2.5, "ok")
    assert (row.ease_after, row.interval_after, row.day_key) == (2.5, 1, "2026-10-26")
    assert row.question_id == q.id
    with pytest.raises(ReviewItemNotFoundError):
        rev(svc, 999, R.GOOD)


def test_due_ordering_and_limits(svc: PracticeService, log: LogFn, frozen_now: datetime) -> None:
    old = log(outcome=QuestionOutcome.FAILED, logged_at=at("2026-10-20"))
    a = failed(log)
    b = failed(log)
    c = failed(log)
    assert b.review_item_id and c.review_item_id and a.review_item_id and old.review_item_id
    rev(svc, c.review_item_id, R.AGAIN)  # lapses=1, due 10-27
    ids = [i.id for i in svc.due_reviews("2026-10-27")]
    assert ids == [
        old.review_item_id,
        c.review_item_id,
        a.review_item_id,
        b.review_item_id,
    ]
    assert len(svc.due_reviews("2026-10-27", limit=2)) == 2
    assert len(svc.due_reviews("2026-10-27", limit=0)) == 1
    assert len(svc.due_reviews("2026-10-27", limit=10_000)) == 4
    assert svc.due_count("2026-10-27") == 4
    assert svc.due_count("2026-10-20") == 0


def test_today_and_summary(svc: PracticeService, log: LogFn, frozen_now: datetime) -> None:
    log(outcome=QuestionOutcome.FAILED, logged_at=at("2026-10-25"))  # due today (26)
    q = failed(log)  # due tomorrow
    assert svc.today().due_reviews == 1
    assert svc.today("2026-10-27").due_reviews == 2
    assert q.review_item_id is not None
    rev(svc, q.review_item_id, R.GOOD)  # early review, due tomorrow again
    s = svc.queue_summary()
    assert (s.due_today, s.due_tomorrow, s.total_items, s.reviewed_today) == (1, 1, 2, 1)


def test_cascade_on_question_delete(svc: PracticeService, log: LogFn, frozen_now: datetime) -> None:
    q = failed(log)
    assert q.review_item_id is not None
    rev(svc, q.review_item_id, R.GOOD)
    svc.delete_question(q.id)
    assert svc.session.scalars(select(ReviewItem)).all() == []
    assert svc.session.scalars(select(ReviewLog)).all() == []


def test_event_published(svc: PracticeService, log: LogFn, frozen_now: datetime) -> None:
    seen: list[ReviewItemReviewed] = []
    bus.subscribe(ReviewItemReviewed, seen.append)
    q = failed(log)
    assert q.review_item_id is not None
    rev(svc, q.review_item_id, R.EASY)
    assert len(seen) == 1
    ev = seen[0]
    assert (ev.review_item_id, ev.question_id, ev.result) == (q.review_item_id, q.id, R.EASY)
    assert ev.day_key == "2026-10-26" and ev.next_due_day == "2026-10-27"


def test_endpoints(client: TestClient) -> None:
    body = {"kind": "probability", "source": "x", "outcome": "solved"}
    qid = client.post("/api/practice/questions", json=body).json()["id"]
    r = client.post(f"/api/practice/questions/{qid}/enqueue")
    assert r.status_code == 201
    item = r.json()
    assert item["question"]["id"] == qid
    assert client.post(f"/api/practice/questions/{qid}/enqueue").status_code == 200
    assert client.post("/api/practice/questions/999/enqueue").status_code == 404

    assert client.get("/api/practice/reviews/due?day_key=2999-01-01").json()[0]["id"] == item["id"]
    assert client.get("/api/practice/reviews/due?day_key=bad").status_code == 422
    assert client.get("/api/practice/reviews/summary").json()["total_items"] == 1

    r = client.post(f"/api/practice/reviews/{item['id']}", json={"result": "good"})
    assert r.status_code == 200 and r.json()["reps"] == 1
    assert client.post("/api/practice/reviews/999", json={"result": "good"}).status_code == 404
    assert (
        client.post(f"/api/practice/reviews/{item['id']}", json={"result": "meh"}).status_code
        == 422
    )

    assert client.delete(f"/api/practice/reviews/{item['id']}").status_code == 204
    assert client.delete(f"/api/practice/reviews/{item['id']}").status_code == 404


def test_auto_enqueue_false_skips_the_review_item(svc: PracticeService) -> None:
    q = svc.log_question(
        schemas.QuestionCreate(
            kind=QuestionKind.PROBABILITY,
            source="Claude tutor",
            outcome=QuestionOutcome.FAILED,
            auto_enqueue=False,
        )
    )
    assert q.review_item_id is None
    assert svc.due_count(shift_day(q.day_key, 1)) == 0
    # PUT with the flag false still creates nothing; enqueue() remains available.
    updated = svc.update_question(
        q.id,
        schemas.QuestionCreate(
            kind=QuestionKind.PROBABILITY,
            source="Claude tutor",
            outcome=QuestionOutcome.HINT,
            auto_enqueue=False,
        ),
    )
    assert updated.review_item_id is None
    assert svc.enqueue(q.id).question.id == q.id
