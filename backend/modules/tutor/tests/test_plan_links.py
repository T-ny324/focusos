"""Planner links: `plan_block_id` on sessions, the start/end events the planner consumes,
`delete_session` (empty sessions only) and the lookup helpers the planner's day view uses."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.core.domain_events import TutorSessionEnded, TutorSessionStarted
from backend.core.events import bus
from backend.modules.tutor.enums import TutorSessionMode
from backend.modules.tutor.service import (
    SessionNotFoundError,
    SessionStateError,
    TopicNotFoundError,
    TutorService,
)
from backend.modules.tutor.tests.conftest import NOW, Freeze, make_tracks
from backend.modules.tutor.tests.test_tutor import attempt


def test_start_session_links_block_and_publishes_event(svc: TutorService) -> None:
    out = svc.start_session(TutorSessionMode.LEARN, "ML day 2", plan_block_id=42)
    assert out.plan_block_id == 42
    started = [e for e in bus.published if isinstance(e, TutorSessionStarted)]
    assert len(started) == 1
    assert (started[0].session_id, started[0].plan_block_id, started[0].day_key) == (
        out.id,
        42,
        "2026-11-05",
    )
    assert svc.get_session(out.id).plan_block_id == 42
    assert svc.sessions_for_blocks([42, 7]) == {42: [svc.get_session(out.id)]}
    assert svc.sessions_for_blocks([]) == {}


def test_start_session_without_block(svc: TutorService) -> None:
    out = svc.start_session(TutorSessionMode.LEARN, "free")
    assert out.plan_block_id is None
    started = [e for e in bus.published if isinstance(e, TutorSessionStarted)]
    assert started[0].plan_block_id is None


def test_end_session_event_carries_block_status_and_end_time(
    svc: TutorService, freeze: Freeze
) -> None:
    sid = svc.start_session(TutorSessionMode.REVIEW, "r", plan_block_id=5).id
    svc.log_attempt(attempt(sid))
    freeze(datetime(2026, 11, 5, 13, 30, tzinfo=UTC))
    svc.end_session(sid, block_status="partial")
    ended = [e for e in bus.published if isinstance(e, TutorSessionEnded)]
    assert len(ended) == 1
    e = ended[0]
    assert (e.session_id, e.plan_block_id, e.block_status, e.attempts) == (sid, 5, "partial", 1)
    assert e.ended_at == datetime(2026, 11, 5, 13, 30, tzinfo=UTC)


def test_end_session_default_block_status_is_none(svc: TutorService) -> None:
    sid = svc.start_session(TutorSessionMode.REVIEW, "r").id
    svc.end_session(sid)
    e = next(x for x in bus.published if isinstance(x, TutorSessionEnded))
    assert e.block_status is None and e.plan_block_id is None and e.ended_at == NOW


def test_delete_session_only_when_empty(svc: TutorService) -> None:
    empty = svc.start_session(TutorSessionMode.REVIEW, "Planning only").id
    svc.end_session(empty)
    full = svc.start_session(TutorSessionMode.DRILL_PROB, "d").id
    svc.log_attempt(attempt(full))
    svc.end_session(full)

    with pytest.raises(SessionStateError, match="1 attempt"):
        svc.delete_session(full)
    svc.delete_session(empty)
    with pytest.raises(SessionNotFoundError):
        svc.get_session(empty)
    with pytest.raises(SessionNotFoundError):
        svc.delete_session(empty)
    assert len(svc.recent_sessions(10)) == 1


def test_delete_open_empty_session_is_allowed_unless_linked(svc: TutorService) -> None:
    """An open planning-only session can be removed (nothing was logged into it) — unless it is
    linked to a planner block, which would stay active forever: end it first."""
    sid = svc.start_session(TutorSessionMode.REVIEW, "oops").id
    svc.delete_session(sid)
    with pytest.raises(SessionStateError, match="no tutor session is open"):
        svc.end_session(None)
    linked = svc.start_session(TutorSessionMode.REVIEW, "on a block", plan_block_id=7).id
    with pytest.raises(SessionStateError, match="linked to planner block 7"):
        svc.delete_session(linked)
    svc.end_session(linked)
    svc.delete_session(linked)
    with pytest.raises(SessionNotFoundError):
        svc.get_session(linked)


def test_attempts_by_ids(svc: TutorService) -> None:
    sid = svc.start_session(TutorSessionMode.DRILL_PROB, "d").id
    a = svc.log_attempt(attempt(sid, item="A"))
    b = svc.log_attempt(attempt(sid, item="B"))
    c = svc.log_attempt(attempt(sid, item="A", is_variant_of=a.id))
    rows = svc.attempts_by_ids([b.id, a.id, 999, a.id])
    assert [r.id for r in rows] == [a.id, b.id]
    assert rows[0].superseded_by == c.id and rows[0].session_id == sid
    assert svc.attempts_by_ids([]) == []


def test_resolve_topic_slug(svc: TutorService) -> None:
    t = svc.resolve_topic_slug("expectation")
    assert (t.track, t.slug) == ("probability", "expectation")
    assert svc.resolve_topic_slug("Probability:expectation").slug == "expectation"
    assert svc.resolve_topic_slug("probability/Expectation").slug == "expectation"
    assert svc.resolve_topic_slug("Dynamic programming").slug == "dynamic-programming"
    with pytest.raises(TopicNotFoundError, match="unknown topic"):
        svc.resolve_topic_slug("nope")
    # the same slug in two tracks needs the prefix
    svc.add_topic("Code", "Expectation")
    with pytest.raises(ValueError, match="several tracks"):
        svc.resolve_topic_slug("expectation")
    assert svc.resolve_topic_slug("Code:expectation").track == "code"
    assert svc.resolve_topic_slug("expectation", "Probability").track == "probability"
    with pytest.raises(TopicNotFoundError, match="unknown topic"):
        svc.resolve_topic_slug("Nope:expectation")


def test_api_plan_block_and_delete(client: TestClient, db: Session) -> None:
    make_tracks(db)
    client.post("/api/tutor/topics", json={"track": "Probability", "name": "Bayes"})
    r = client.post("/api/tutor/sessions", json={"mode": "learn", "goal": "g", "plan_block_id": 9})
    assert r.status_code == 201 and r.json()["plan_block_id"] == 9
    sid = r.json()["id"]
    assert client.get(f"/api/tutor/sessions/{sid}").json()["plan_block_id"] == 9
    bad = client.post("/api/tutor/sessions/current/end", json={"block_status": "meh"})
    assert bad.status_code == 422
    end = client.post("/api/tutor/sessions/current/end", json={"block_status": "skipped"})
    assert end.status_code == 200
    ended = [e for e in bus.published if isinstance(e, TutorSessionEnded)]
    assert ended[-1].block_status == "skipped" and ended[-1].plan_block_id == 9

    assert client.delete(f"/api/tutor/sessions/{sid}").status_code == 204
    assert client.get(f"/api/tutor/sessions/{sid}").status_code == 404
    assert client.delete(f"/api/tutor/sessions/{sid}").status_code == 404

    sid2 = client.post("/api/tutor/sessions", json={"mode": "learn", "goal": "g"}).json()["id"]
    body = {
        "track": "Probability",
        "topic": "Bayes",
        "item": "x",
        "result": "correct",
        "hint_rung": 0,
        "target_seconds": 60,
    }
    assert client.post("/api/tutor/attempts", json=body).status_code == 201
    r = client.delete(f"/api/tutor/sessions/{sid2}")
    assert r.status_code == 409 and "cannot be deleted" in r.json()["detail"]
    assert client.get(f"/api/tutor/sessions/{sid2}").status_code == 200
