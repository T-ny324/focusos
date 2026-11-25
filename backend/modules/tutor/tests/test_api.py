from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.modules.tutor import service as tutor_service

JULY = datetime(2026, 7, 1, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tutor_service, "now_utc", lambda: JULY)


# The app fixture seeds seed/tutor.yaml: "Quant finance" is a seeded track (plan_track_key
# brainteasers, so attempts mirror into the practice log) that starts without topics.
TRACK = "Quant finance"
TRACK_SLUG = "quant-finance"


def mk_topic(client: TestClient, track: str = TRACK, name: str = "Options") -> dict[str, Any]:
    r = client.post("/api/tutor/topics", json={"track": track, "name": name})
    assert r.status_code == 201, r.text
    return dict(r.json())


def mk_session(client: TestClient, mode: str = "drill_prob") -> dict[str, Any]:
    r = client.post("/api/tutor/sessions", json={"mode": mode, "goal": "g"})
    assert r.status_code == 201, r.text
    return dict(r.json())


def attempt_body(sid: int, **extra: Any) -> dict[str, Any]:
    return {
        "session_id": sid,
        "track": TRACK_SLUG,
        "topic": "options",
        "item": "Coupons",
        "result": "Correct",
        "target_seconds": 120,
        "time_seconds": 60,
        **extra,
    }


def test_status(client: TestClient) -> None:
    assert client.get("/api/tutor/_status").json()["implemented"] is True


def test_topics_endpoints(client: TestClient) -> None:
    t = mk_topic(client)
    assert t["slug"] == "options" and t["track"] == TRACK_SLUG
    assert (
        client.post("/api/tutor/topics", json={"track": TRACK, "name": "OPTIONS"}).status_code
        == 409
    )
    assert client.post("/api/tutor/topics", json={"track": "Nope", "name": "x"}).status_code == 404
    r = client.patch(f"/api/tutor/topics/{t['id']}", json={"active": False})
    assert r.status_code == 200 and r.json()["active"] is False
    assert t["archived"] is False
    assert r.json()["archived"] is True and r.json()["archived_at"] is not None
    assert client.get(f"/api/tutor/topics?track={TRACK_SLUG}").json() == []
    assert (
        len(client.get(f"/api/tutor/topics?track={TRACK_SLUG}&include_archived=true").json()) == 1
    )
    assert (
        len(client.get("/api/tutor/topics?track=quant%20FINANCE&include_archived=true").json()) == 1
    )
    assert client.get("/api/tutor/topics?track=zzz").status_code == 404
    assert client.patch("/api/tutor/topics/999", json={"active": True}).status_code == 404


def test_session_flow(client: TestClient) -> None:
    mk_topic(client)
    s = mk_session(client)
    assert s["started_at"].endswith("+01:00") and s["summary"] is None
    r = client.post("/api/tutor/sessions", json={"mode": "learn", "goal": "x"})
    assert r.status_code == 409 and "still open" in r.json()["detail"]
    bad = client.post("/api/tutor/sessions", json={"mode": "chat", "goal": "x"})
    assert bad.status_code == 422
    assert "drill_prob" in bad.text and "diagnostic" in bad.text

    a = client.post("/api/tutor/attempts", json=attempt_body(s["id"]))
    assert a.status_code == 201, a.text
    body = a.json()
    assert body["interval_days"] == 5 and body["next_due"] == "2026-07-06"
    assert body["question_id"] and body["topic"] == "Options"
    assert body["attempted_at"] == "2026-07-01T13:00:00+01:00"

    end = client.post(
        f"/api/tutor/sessions/{s['id']}/end",
        json={"gains": "g", "habits_observed": "h", "next_session_plan": ["a"]},
    )
    assert end.status_code == 200 and end.json()["summary"]["attempts"] == 1
    assert end.json()["summary"]["score"] == 1.0
    assert client.post(f"/api/tutor/sessions/{s['id']}/end", json={}).status_code == 409
    assert client.get(f"/api/tutor/sessions/{s['id']}").status_code == 200
    assert client.get("/api/tutor/sessions/999").status_code == 404
    assert len(client.get("/api/tutor/sessions?n=3").json()) == 1
    assert client.get("/api/tutor/sessions?n=0").status_code == 422
    # ended session
    assert client.post("/api/tutor/attempts", json=attempt_body(s["id"])).status_code == 409


def test_attempt_errors(client: TestClient) -> None:
    mk_topic(client)
    s = mk_session(client)
    sid = s["id"]
    post = client.post
    assert post("/api/tutor/attempts", json=attempt_body(999)).status_code == 404
    assert post("/api/tutor/attempts", json=attempt_body(sid, topic="zzz")).status_code == 404
    assert post("/api/tutor/attempts", json=attempt_body(sid, is_variant_of=999)).status_code == 404
    r = post("/api/tutor/attempts", json=attempt_body(sid, result="meh"))
    assert r.status_code == 422
    for v in ("correct", "right_idea_flawed", "wrong", "correct_too_slow"):
        assert v in r.text
    r = post("/api/tutor/attempts", json=attempt_body(sid, error_tags=["BAD"]))
    assert r.status_code == 422 and "PATTERN-MISS" in r.text
    assert post("/api/tutor/attempts", json=attempt_body(sid, track="x")).status_code == 404
    assert post("/api/tutor/attempts", json=attempt_body(sid, hint_rung=5)).status_code == 422
    assert post("/api/tutor/attempts", json=attempt_body(sid, target_seconds=0)).status_code == 422
    assert post("/api/tutor/attempts", json=attempt_body(sid, time_seconds=-1)).status_code == 422
    err = post("/api/tutor/attempts", json=attempt_body(sid, topic="zzz")).json()["detail"]
    assert "Options" in err


def test_due_mastery_error_tags(client: TestClient) -> None:
    mk_topic(client)
    sid = mk_session(client)["id"]
    client.post(
        "/api/tutor/attempts",
        json=attempt_body(sid, result="wrong", error_tags=["setup"], item="A"),
    )
    due = client.get("/api/tutor/attempts/due").json()
    assert len(due) == 1 and due[0]["days_overdue"] == 0 and due[0]["error_tags"] == ["SETUP"]
    assert client.get("/api/tutor/attempts/due?as_of=2026-06-30").json() == []
    assert client.get("/api/tutor/attempts/due?as_of=2026-13-45").status_code == 422
    assert client.get("/api/tutor/attempts/due?as_of=bad").status_code == 422

    m = [x for x in client.get("/api/tutor/mastery").json() if x["track"] == TRACK_SLUG]
    assert m[0]["level"] == 1 and m[0]["label"] == "Exposed" and m[0]["next_due"] == "2026-07-01"
    put = client.put(
        "/api/tutor/mastery",
        json={"track": TRACK_SLUG, "topic": "Options", "level": 3, "notes": "n"},
    )
    assert put.status_code == 200 and put.json()["label"] == "Independent"
    for body in (
        {"track": TRACK, "topic": "Options", "level": 5},
        {"track": TRACK, "topic": "Options", "level": -1},
    ):
        assert client.put("/api/tutor/mastery", json=body).status_code == 422
    nf = client.put("/api/tutor/mastery", json={"track": TRACK, "topic": "zzz", "level": 1})
    assert nf.status_code == 404

    et = client.get("/api/tutor/error-tags").json()
    assert et["counts"]["SETUP"] == 1 and et["attempts_considered"] == 1 and len(et["counts"]) == 11
    assert client.get("/api/tutor/error-tags?last_n_sessions=1&since=2026-07-01").status_code == 200
    assert client.get("/api/tutor/error-tags?since=2026-7-1").status_code == 422


def test_habit_notes(client: TestClient) -> None:
    r = client.post("/api/tutor/habit-notes", json={"text": " rushes "})
    assert r.status_code == 201 and r.json()["text"] == "rushes"
    assert client.post("/api/tutor/habit-notes", json={"text": "  "}).status_code == 422
    assert [n["text"] for n in client.get("/api/tutor/habit-notes").json()] == ["rushes"]


def test_import(client: TestClient) -> None:
    mk_topic(client)
    live = mk_session(client)
    body = {
        "mode": "mock",
        "goal": "old",
        "started_at": "2026-06-01T10:00:00Z",
        "ended_at": "2026-06-01T10:20:00Z",
        "attempts": [
            {
                "track": TRACK,
                "topic": "Options",
                "item": "q",
                "result": "wrong",
                "target_seconds": 60,
            }
        ],
    }
    r = client.post("/api/tutor/import", json=body)
    assert r.status_code == 201, r.text
    assert r.json()["imported"] is True and r.json()["started_at"] == "2026-06-01T11:00:00+01:00"
    assert client.get(f"/api/tutor/sessions/{live['id']}").json()["ended_at"] is None
    body["attempts"][0]["topic"] = "zzz"  # type: ignore[index]
    assert client.post("/api/tutor/import", json=body).status_code == 404
    body["mode"] = "bogus"
    assert client.post("/api/tutor/import", json=body).status_code == 422


def test_current_session_routes(client: TestClient) -> None:
    """`/sessions/current` and an attempt without `session_id` resolve to the one open session."""
    mk_topic(client)
    assert client.get("/api/tutor/sessions/current").status_code == 404
    body = attempt_body(0)
    del body["session_id"]
    r = client.post("/api/tutor/attempts", json=body)
    assert r.status_code == 409 and "no tutor session is open" in r.json()["detail"]
    assert client.post("/api/tutor/sessions/current/end", json={}).status_code == 409

    s = mk_session(client)
    cur = client.get("/api/tutor/sessions/current")
    assert cur.status_code == 200 and cur.json()["id"] == s["id"]
    a = client.post("/api/tutor/attempts", json=body)
    assert a.status_code == 201, a.text
    assert a.json()["session_id"] == s["id"]
    a = client.post("/api/tutor/attempts", json={**body, "session_id": None})
    assert a.status_code == 201 and a.json()["session_id"] == s["id"]

    end = client.post("/api/tutor/sessions/current/end", json={"gains": "g"})
    assert end.status_code == 200, end.text
    assert end.json()["id"] == s["id"] and end.json()["summary"]["attempts"] == 2
    assert client.get("/api/tutor/sessions/current").status_code == 404
    assert client.post("/api/tutor/attempts", json=body).status_code == 409
