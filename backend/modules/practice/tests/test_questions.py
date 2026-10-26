"""Question CRUD: create (201 + event), list filters/ordering, PUT semantics, delete, 404s,
day_key around the 04:00 Europe/London rollover."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.core.domain_events import QuestionLogged
from backend.core.events import bus
from backend.core.types import QuestionKind, QuestionOutcome
from backend.modules.practice import schemas
from backend.modules.practice.models import Question
from backend.modules.practice.service import PracticeService, QuestionNotFoundError
from backend.modules.practice.tests.conftest import NOW, LogFn, at

URL = "/api/practice/questions"


def body(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "kind": "leetcode",
        "source": "LeetCode",
        "title": "Two Sum",
        "topics": ["Hash Map", "two pointers"],
        "difficulty": 2,
        "outcome": "solved",
        "time_minutes": 12.5,
        "language": "C++",
        "insight": "one pass with a map",
        "url": "https://leetcode.com/problems/two-sum",
    }
    data.update(overrides)
    return data


def logged_events() -> list[QuestionLogged]:
    return [e for e in bus.published if isinstance(e, QuestionLogged)]


# --- create -------------------------------------------------------------------------


def test_create_returns_201_with_normalised_topics_and_day_key(
    client: TestClient, frozen_now: datetime
) -> None:
    r = client.post(URL, json=body())
    assert r.status_code == 201
    q = r.json()
    assert isinstance(q["id"], int)
    assert q["kind"] == "leetcode"
    assert q["source"] == "LeetCode"
    assert q["title"] == "Two Sum"
    assert q["topics"] == ["hash-map", "two-pointers"]
    assert q["difficulty"] == 2
    assert q["outcome"] == "solved"
    assert q["time_minutes"] == 12.5
    assert q["language"] == "C++"
    assert q["insight"] == "one pass with a map"
    assert q["url"] == "https://leetcode.com/problems/two-sum"
    assert datetime.fromisoformat(q["logged_at"]) == NOW
    assert q["day_key"] == "2026-10-26"
    assert q["review_item_id"] is None


def test_create_applies_schema_defaults(client: TestClient, frozen_now: datetime) -> None:
    q = client.post(URL, json={"kind": "probability", "source": "Green book", "outcome": "hint"})
    assert q.status_code == 201
    assert q.json()["difficulty"] == 3
    assert q.json()["topics"] == []
    assert q.json()["title"] is None
    assert q.json()["time_minutes"] is None


def test_create_publishes_question_logged(client: TestClient, frozen_now: datetime) -> None:
    r = client.post(
        URL, json=body(topics=["DP", "Graphs", "dp"], outcome="failed", time_minutes=30)
    )
    events = logged_events()
    assert len(events) == 1
    ev = events[0]
    assert ev.question_id == r.json()["id"]
    assert ev.kind == QuestionKind.LEETCODE
    assert ev.topics == ("dp", "graphs")
    assert ev.difficulty == 2
    assert ev.outcome == QuestionOutcome.FAILED
    assert ev.time_minutes == 30
    assert ev.day_key == "2026-10-26"


def test_create_validation_422(client: TestClient) -> None:
    assert client.post(URL, json={"kind": "probability"}).status_code == 422  # missing fields
    assert client.post(URL, json=body(difficulty=6)).status_code == 422
    assert client.post(URL, json=body(difficulty=0)).status_code == 422
    assert client.post(URL, json=body(kind="sudoku")).status_code == 422
    assert client.post(URL, json=body(outcome="meh")).status_code == 422
    assert client.post(URL, json=body(time_minutes=-1)).status_code == 422
    assert client.post(URL, json=body(source="   ")).status_code == 422  # stripped -> empty
    assert logged_events() == []


def test_create_strips_whitespace(client: TestClient) -> None:
    q = client.post(URL, json=body(source="  LeetCode ", title="  ", language=" C++ ")).json()
    assert q["source"] == "LeetCode"
    assert q["title"] is None  # blank optional -> null
    assert q["language"] == "C++"


# --- day_key around the rollover -------------------------------------------------------


@pytest.mark.parametrize(
    ("logged_at", "expected_day"),
    [
        # 26 Oct 2026 is GMT (clocks went back on the 25th): 03:30Z = 03:30 local, before 04:00
        ("2026-10-26T03:30:00Z", "2026-10-25"),
        ("2026-10-26T04:00:00Z", "2026-10-26"),
        ("2026-10-26T23:59:00Z", "2026-10-26"),
        # BST: 00:30Z = 01:30 local -> previous logical day; 03:00Z = 04:00 local -> new day
        ("2026-07-10T00:30:00Z", "2026-07-09"),
        ("2026-07-10T03:00:00Z", "2026-07-10"),
        # naive timestamps are taken as UTC
        ("2026-10-26T03:59:00", "2026-10-25"),
        # an explicit offset is honoured: 04:30 at +01:00 is 03:30Z -> previous day
        ("2026-10-26T04:30:00+01:00", "2026-10-25"),
    ],
)
def test_explicit_logged_at_sets_day_key(
    client: TestClient, logged_at: str, expected_day: str
) -> None:
    r = client.post(URL, json=body(logged_at=logged_at))
    assert r.status_code == 201
    assert r.json()["day_key"] == expected_day
    assert logged_events()[-1].day_key == expected_day


def test_default_logged_at_is_now_and_respects_rollover(
    svc: PracticeService, monkeypatch: pytest.MonkeyPatch
) -> None:
    late = datetime(2026, 10, 26, 3, 59, tzinfo=UTC)
    monkeypatch.setattr("backend.modules.practice.service.now_utc", lambda: late)
    out = svc.log_question(
        schemas.QuestionCreate(
            kind=QuestionKind.BRAINTEASER, source="Heard on the street", outcome="solved"
        )
    )
    assert out.logged_at == late
    assert out.day_key == "2026-10-25"


# --- update (PUT) --------------------------------------------------------------------------


def test_put_replaces_every_field_and_recomputes_day_key(client: TestClient) -> None:
    created = client.post(URL, json=body(logged_at="2026-10-20T10:00:00Z")).json()
    r = client.put(
        f"{URL}/{created['id']}",
        json={
            "kind": "probability",
            "source": "Green book",
            "outcome": "hint",
            "topics": ["Markov chains", "markov_chains"],
            "logged_at": "2026-10-22T10:00:00Z",
        },
    )
    assert r.status_code == 200
    q = r.json()
    assert q["id"] == created["id"]
    assert q["kind"] == "probability"
    assert q["source"] == "Green book"
    assert q["outcome"] == "hint"
    assert q["topics"] == ["markov-chains"]
    assert q["difficulty"] == 3  # the schema default replaced the earlier 2
    for field in ("title", "time_minutes", "language", "insight", "url"):
        assert q[field] is None, field
    assert q["day_key"] == "2026-10-22"
    assert client.get(URL).json() == [q]
    assert len(logged_events()) == 1  # the create; PUT publishes nothing


def test_put_without_logged_at_keeps_original_timestamp(client: TestClient) -> None:
    created = client.post(URL, json=body(logged_at="2026-10-20T10:00:00Z")).json()
    q = client.put(
        f"{URL}/{created['id']}",
        json={"kind": "leetcode", "source": "LeetCode", "outcome": "solved", "topics": ["dp"]},
    ).json()
    assert q["logged_at"] == created["logged_at"]
    assert q["day_key"] == "2026-10-20"
    assert q["topics"] == ["dp"]


def test_put_validation_422(client: TestClient) -> None:
    created = client.post(URL, json=body()).json()
    assert client.put(f"{URL}/{created['id']}", json={"kind": "leetcode"}).status_code == 422


# --- delete / 404 ---------------------------------------------------------------------------


def test_delete_returns_204_then_404(client: TestClient) -> None:
    created = client.post(URL, json=body()).json()
    assert client.delete(f"{URL}/{created['id']}").status_code == 204
    assert client.delete(f"{URL}/{created['id']}").status_code == 404
    assert client.get(URL).json() == []


def test_unknown_id_404s(client: TestClient) -> None:
    assert client.put(f"{URL}/999", json=body()).status_code == 404
    assert client.delete(f"{URL}/999").status_code == 404
    assert "999" in client.delete(f"{URL}/999").json()["detail"]


def test_service_raises_question_not_found(svc: PracticeService) -> None:
    with pytest.raises(QuestionNotFoundError) as excinfo:
        svc.delete_question(42)
    assert excinfo.value.question_id == 42
    with pytest.raises(QuestionNotFoundError):
        svc.update_question(
            42, schemas.QuestionCreate(kind="probability", source="x", outcome="solved")
        )


# --- list -----------------------------------------------------------------------------------


def test_list_newest_first_with_inclusive_range_kind_and_limit(client: TestClient) -> None:
    rows = [
        ("a", "probability", "2026-10-20T10:00:00Z"),
        ("b", "leetcode", "2026-10-21T10:00:00Z"),
        ("c", "probability", "2026-10-22T10:00:00Z"),
        ("d", "brainteaser", "2026-10-23T10:00:00Z"),
        ("e", "leetcode", "2026-10-21T09:00:00Z"),  # same day as b, earlier
    ]
    for title, kind, logged_at in rows:
        assert (
            client.post(URL, json=body(title=title, kind=kind, logged_at=logged_at)).status_code
            == 201
        )

    def titles(**params: Any) -> list[str]:
        r = client.get(URL, params=params)
        assert r.status_code == 200
        return [q["title"] for q in r.json()]

    assert titles() == ["d", "c", "b", "e", "a"]
    assert titles(start="2026-10-21", end="2026-10-22") == ["c", "b", "e"]  # both ends inclusive
    assert titles(start="2026-10-22") == ["d", "c"]
    assert titles(end="2026-10-21") == ["b", "e", "a"]
    assert titles(kind="leetcode") == ["b", "e"]
    assert titles(kind="leetcode", start="2026-10-21", end="2026-10-21") == ["b", "e"]
    assert titles(limit=2) == ["d", "c"]
    assert titles(start="", end="") == ["d", "c", "b", "e", "a"]  # empty = no bound
    assert titles(start="2026-10-24") == []


def test_list_query_validation(client: TestClient) -> None:
    assert client.get(URL, params={"start": "yesterday"}).status_code == 422
    assert client.get(URL, params={"end": "2026-1-1"}).status_code == 422
    assert client.get(URL, params={"kind": "sudoku"}).status_code == 422
    assert client.get(URL, params={"limit": 0}).status_code == 422
    assert client.get(URL, params={"limit": 1001}).status_code == 422


def test_list_tie_breaks_same_timestamp_by_id_desc(log: LogFn, svc: PracticeService) -> None:
    first = log(title="first", logged_at=NOW)
    second = log(title="second", logged_at=NOW)
    assert [q.id for q in svc.list_questions()] == [second.id, first.id]


def test_list_service_caps_limit_at_1000(db: Session, svc: PracticeService) -> None:
    db.add_all(
        Question(
            kind=QuestionKind.PROBABILITY,
            source="bulk",
            topics=[],
            difficulty=3,
            outcome=QuestionOutcome.SOLVED,
            logged_at=NOW + timedelta(seconds=i),
            day_key="2026-10-26",
        )
        for i in range(1001)
    )
    db.commit()
    assert len(svc.list_questions(limit=5000)) == 1000
    assert len(svc.list_questions(limit=0)) == 1
    assert len(svc.list_questions(limit=1000)) == 1000


def test_list_returns_schema_objects_from_service(log: LogFn, svc: PracticeService) -> None:
    log(topics=["Bayes"], logged_at=at("2026-10-20"))
    log(kind=QuestionKind.LEETCODE, source="LeetCode", logged_at=at("2026-10-21"))
    rows = svc.list_questions(kind=QuestionKind.PROBABILITY)
    assert len(rows) == 1
    assert isinstance(rows[0], schemas.QuestionOut)
    assert rows[0].topics == ["bayes"]
    assert rows[0].day_key == "2026-10-20"
