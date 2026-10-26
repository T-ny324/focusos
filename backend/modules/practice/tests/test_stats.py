"""today / counts_by_kind, topic_stats maths and ordering, accuracy_trend week grouping,
M2 stubs and module status."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from backend.core.types import QuestionKind, QuestionOutcome, ReviewResult
from backend.modules.practice import schemas
from backend.modules.practice.service import PracticeService
from backend.modules.practice.tests.conftest import NOW, LogFn, at

P, B, L = QuestionKind.PROBABILITY, QuestionKind.BRAINTEASER, QuestionKind.LEETCODE
SOLVED, FAILED, HINT = QuestionOutcome.SOLVED, QuestionOutcome.FAILED, QuestionOutcome.HINT


# --- today / counts_by_kind -------------------------------------------------------------


def test_today_empty_has_every_kind(svc: PracticeService, frozen_now: datetime) -> None:
    assert svc.today() == schemas.TodayPractice(
        day_key="2026-10-26",
        total=0,
        by_kind={P: 0, B: 0, L: 0},
        solved=0,
        failed_or_hint=0,
        due_reviews=0,
    )
    assert svc.counts_by_kind("2026-10-26") == {P: 0, B: 0, L: 0}


def test_today_counts(log: LogFn, svc: PracticeService, frozen_now: datetime) -> None:
    log(kind=P, outcome=SOLVED)
    log(kind=P, outcome=FAILED)
    log(kind=L, outcome=HINT)
    log(kind=L, outcome=SOLVED, logged_at=at("2026-10-25"))  # yesterday
    log(kind=B, outcome=SOLVED, logged_at=datetime(2026, 10, 26, 3, 30, tzinfo=UTC))  # pre-rollover

    t = svc.today()
    assert t.day_key == "2026-10-26"
    assert t.total == 3
    assert t.by_kind == {P: 2, B: 0, L: 1}
    assert t.solved == 1
    assert t.failed_or_hint == 2
    assert t.due_reviews == 0

    yesterday = svc.today("2026-10-25")
    assert yesterday.total == 2
    assert yesterday.by_kind == {P: 0, B: 1, L: 1}
    assert svc.counts_by_kind("2026-10-26") == {P: 2, B: 0, L: 1}
    assert svc.counts_by_kind("2026-10-25") == {P: 0, B: 1, L: 1}
    assert svc.counts_by_kind("2000-01-01") == {P: 0, B: 0, L: 0}


def test_today_endpoint(client: TestClient, frozen_now: datetime) -> None:
    client.post(
        "/api/practice/questions",
        json={"kind": "probability", "source": "Green book", "outcome": "failed"},
    )
    r = client.get("/api/practice/today")
    assert r.status_code == 200
    assert r.json() == {
        "day_key": "2026-10-26",
        "total": 1,
        "by_kind": {"probability": 1, "brainteaser": 0, "leetcode": 0},
        "solved": 0,
        "failed_or_hint": 1,
        "due_reviews": 0,
    }
    assert client.get("/api/practice/today", params={"day_key": "2026-01-01"}).json()["total"] == 0
    assert client.get("/api/practice/today", params={"day_key": ""}).json()["total"] == 1
    assert client.get("/api/practice/today", params={"day_key": "bad"}).status_code == 422


# --- topic_stats ------------------------------------------------------------------------


def test_topic_stats_maths_and_weakest_first(log: LogFn, svc: PracticeService) -> None:
    # probability/bayes: 3 attempts, 1 solved, minutes 10 + 20 (one unknown) -> 1/3, avg 15
    log(topics=["Bayes"], outcome=SOLVED, time_minutes=10, logged_at=at("2026-10-20"))
    log(topics=["bayes"], outcome=FAILED, time_minutes=20, logged_at=at("2026-10-22"))
    log(topics=["bayes", "expectation"], outcome=HINT, logged_at=at("2026-10-21"))
    # leetcode/dp: 2/2 solved, no timings -> 1.0, avg None
    log(kind=L, topics=["dp"], outcome=SOLVED, logged_at=at("2026-10-21"))
    log(kind=L, topics=["dp"], outcome=SOLVED, logged_at=at("2026-10-19"))
    # the same topic under another kind is a separate row
    log(kind=L, topics=["bayes"], outcome=FAILED, logged_at=at("2026-10-19"))
    log(topics=[], outcome=FAILED, logged_at=at("2026-10-19"))  # untagged: contributes nothing

    stats = svc.topic_stats()
    assert [(s.topic, s.kind) for s in stats] == [
        ("bayes", L),  # 0.0, 1 attempt (alphabetical tie-break with expectation)
        ("expectation", P),  # 0.0, 1 attempt
        ("bayes", P),  # 0.33
        ("dp", L),  # 1.0
    ]
    by_key = {(s.topic, s.kind): s for s in stats}
    bayes = by_key[("bayes", P)]
    assert (bayes.attempts, bayes.solved) == (3, 1)
    assert bayes.accuracy == pytest.approx(1 / 3)
    assert bayes.avg_minutes == pytest.approx(15.0)
    assert bayes.last_attempt_day == "2026-10-22"
    dp = by_key[("dp", L)]
    assert (dp.attempts, dp.solved, dp.accuracy, dp.avg_minutes) == (2, 2, 1.0, None)
    assert dp.last_attempt_day == "2026-10-21"
    expectation = by_key[("expectation", P)]
    assert (expectation.attempts, expectation.solved, expectation.accuracy) == (1, 0, 0.0)
    assert expectation.avg_minutes is None


def test_topic_stats_more_attempts_rank_weaker_on_equal_accuracy(
    log: LogFn, svc: PracticeService
) -> None:
    log(topics=["once"], outcome=FAILED, logged_at=NOW)
    for _ in range(3):
        log(topics=["thrice"], outcome=FAILED, logged_at=NOW)
    assert [s.topic for s in svc.topic_stats()] == ["thrice", "once"]


def test_topic_stats_range_is_inclusive(log: LogFn, svc: PracticeService) -> None:
    for day in ("2026-10-20", "2026-10-21", "2026-10-22"):
        log(topics=["a"], logged_at=at(day))
    assert svc.topic_stats(start="2026-10-21", end="2026-10-21")[0].attempts == 1
    assert svc.topic_stats(start="2026-10-21")[0].attempts == 2
    assert svc.topic_stats(end="2026-10-21")[0].attempts == 2
    assert svc.topic_stats()[0].attempts == 3
    assert svc.topic_stats(start="2026-10-23") == []


def test_topics_endpoint(client: TestClient) -> None:
    client.post(
        "/api/practice/questions",
        json={
            "kind": "leetcode",
            "source": "LeetCode",
            "outcome": "failed",
            "topics": ["Graphs"],
            "time_minutes": 25,
            "logged_at": "2026-10-20T10:00:00Z",
        },
    )
    r = client.get("/api/practice/topics")
    assert r.status_code == 200
    assert r.json() == [
        {
            "topic": "graphs",
            "kind": "leetcode",
            "attempts": 1,
            "solved": 0,
            "accuracy": 0.0,
            "avg_minutes": 25.0,
            "last_attempt_day": "2026-10-20",
        }
    ]
    assert client.get("/api/practice/topics", params={"start": "2026-10-21"}).json() == []
    assert client.get("/api/practice/topics", params={"end": "2026-10-20"}).json() != []
    assert client.get("/api/practice/topics", params={"start": "nope"}).status_code == 422


# --- accuracy_trend ----------------------------------------------------------------------


def test_accuracy_trend_groups_by_iso_week_and_kind(
    log: LogFn, svc: PracticeService, frozen_now: datetime
) -> None:
    # NOW is Monday 26 Oct 2026 = 2026-W44. W43 = 19-25 Oct, W42 = 12-18 Oct, W41 = 5-11 Oct.
    log(kind=P, outcome=SOLVED, time_minutes=10, logged_at=at("2026-10-26"))  # W44
    log(kind=P, outcome=FAILED, time_minutes=30, logged_at=at("2026-10-27"))  # W44
    log(kind=L, outcome=SOLVED, logged_at=at("2026-10-25"))  # W43 (Sunday)
    log(kind=L, outcome=HINT, logged_at=datetime(2026, 10, 26, 3, 0, tzinfo=UTC))  # pre-rollover
    log(kind=P, outcome=HINT, logged_at=at("2026-10-19"))  # W43 (Monday)
    log(kind=B, outcome=SOLVED, logged_at=at("2026-10-12"))  # W42
    log(kind=P, outcome=SOLVED, logged_at=at("2026-10-11"))  # W41

    two = svc.accuracy_trend(weeks=2)
    assert [(p.week_key, p.kind) for p in two] == [
        ("2026-W43", P),
        ("2026-W43", L),
        ("2026-W44", P),
    ]
    w43p, w43l, w44p = two
    assert (w43p.attempts, w43p.accuracy, w43p.avg_minutes) == (1, 0.0, None)
    assert (w43l.attempts, w43l.accuracy, w43l.avg_minutes) == (2, 0.5, None)
    assert (w44p.attempts, w44p.accuracy, w44p.avg_minutes) == (2, 0.5, 20.0)

    assert [(p.week_key, p.kind) for p in svc.accuracy_trend(weeks=3)] == [
        ("2026-W42", B),
        ("2026-W43", P),
        ("2026-W43", L),
        ("2026-W44", P),
    ]
    assert [p.week_key for p in svc.accuracy_trend(weeks=12)][:2] == ["2026-W41", "2026-W42"]
    assert [(p.week_key, p.kind) for p in svc.accuracy_trend(weeks=1)] == [("2026-W44", P)]
    assert svc.accuracy_trend(weeks=0) == svc.accuracy_trend(weeks=1)


def test_accuracy_trend_empty(svc: PracticeService, frozen_now: datetime) -> None:
    assert svc.accuracy_trend() == []


def test_trend_endpoint(client: TestClient, frozen_now: datetime) -> None:
    client.post(
        "/api/practice/questions",
        json={"kind": "brainteaser", "source": "s", "outcome": "solved", "time_minutes": 4},
    )
    r = client.get("/api/practice/trend")
    assert r.status_code == 200
    assert r.json() == [
        {
            "week_key": "2026-W44",
            "kind": "brainteaser",
            "attempts": 1,
            "accuracy": 1.0,
            "avg_minutes": 4.0,
        }
    ]
    assert client.get("/api/practice/trend", params={"weeks": 1}).json() == r.json()
    assert client.get("/api/practice/trend", params={"weeks": 0}).status_code == 422
    assert client.get("/api/practice/trend", params={"weeks": 105}).status_code == 422


# --- M2 stubs / status --------------------------------------------------------------------


def test_m2_methods_raise_not_implemented(svc: PracticeService) -> None:
    with pytest.raises(NotImplementedError, match="M2"):
        svc.due_reviews()
    with pytest.raises(NotImplementedError, match="M2"):
        svc.review(1, schemas.ReviewRequest(result=ReviewResult.GOOD))
    with pytest.raises(NotImplementedError, match="M2"):
        svc.enqueue(1)


def test_status_reports_implemented(client: TestClient) -> None:
    assert client.get("/api/practice/_status").json() == {
        "module": "practice",
        "milestone": "M1",
        "implemented": True,
    }
    mods = {m["name"]: m for m in client.get("/api/modules").json()}
    assert mods["practice"]["implemented"] is True
    assert client.get("/api/practice/reviews/due").status_code == 404  # M2, not mounted
