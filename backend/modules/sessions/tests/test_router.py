"""HTTP contract via the TestClient (lifespan, in-memory DB, seeded prefs)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.modules.sessions.tests.conftest import (
    MONDAY_10,
    FakeClock,
    finish_payload,
    start_payload,
)

BASE = "/api/sessions"


def test_status_route_reports_implemented(client: TestClient) -> None:
    assert client.get(f"{BASE}/_status").json() == {
        "module": "sessions",
        "milestone": "M1",
        "implemented": True,
    }


def test_start_returns_201_with_defaults(client: TestClient, clock: FakeClock) -> None:
    r = client.post(BASE, json=start_payload())
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["state"] == "running"
    assert body["track_key"] == "probability"
    assert body["preset"] == {"kind": "deepwork", "work_minutes": 50, "break_minutes": 10}
    assert body["planned_minutes"] == 50
    assert body["day_key"] == "2026-10-26"
    assert body["started_at"].startswith("2026-10-26T10:00:00")
    assert body["distractions"] == []
    assert body["plan_block_id"] is None


def test_start_validation_422(client: TestClient, clock: FakeClock) -> None:
    assert client.post(BASE, json={"track_key": "probability"}).status_code == 422
    assert client.post(BASE, json=start_payload(intention="")).status_code == 422
    assert client.post(BASE, json=start_payload(preset={"kind": "nope"})).status_code == 422
    assert client.post(BASE, json=start_payload(planned_minutes=0)).status_code == 422


def test_double_start_409_names_current_session(client: TestClient, clock: FakeClock) -> None:
    first = client.post(BASE, json=start_payload()).json()
    r = client.post(BASE, json=start_payload(track_key="leetcode"))
    assert r.status_code == 409
    assert str(first["id"]) in r.json()["detail"]
    assert client.get(f"{BASE}/current").json()["id"] == first["id"]


def test_current_is_null_without_session(client: TestClient) -> None:
    r = client.get(f"{BASE}/current")
    assert r.status_code == 200 and r.json() is None


def test_full_timer_flow(client: TestClient, clock: FakeClock) -> None:
    sid = client.post(BASE, json=start_payload()).json()["id"]
    clock.advance(minutes=20)
    paused = client.post(f"{BASE}/{sid}/pause")
    assert paused.status_code == 200 and paused.json()["state"] == "paused"
    assert paused.json()["paused_at"] is not None
    assert client.post(f"{BASE}/{sid}/pause").status_code == 409
    clock.advance(minutes=5)
    resumed = client.post(f"{BASE}/{sid}/resume")
    assert resumed.status_code == 200
    assert resumed.json()["state"] == "running" and resumed.json()["paused_seconds"] == 300
    assert client.post(f"{BASE}/{sid}/resume").status_code == 409
    d = client.post(f"{BASE}/{sid}/distractions", json={"note": "phone"})
    assert d.status_code == 201 and d.json()["session_id"] == sid and d.json()["note"] == "phone"
    assert client.get(f"{BASE}/{sid}").json()["state"] == "running"
    clock.advance(minutes=25)
    done = client.post(f"{BASE}/{sid}/finish", json=finish_payload(interruptions=1))
    assert done.status_code == 200, done.text
    body = done.json()
    assert body["state"] == "finished" and body["actual_minutes"] == 45
    assert body["focus_rating"] == 4 and body["outcome"] == "done" and body["interruptions"] == 1
    assert [x["note"] for x in body["distractions"]] == ["phone"]
    assert client.post(f"{BASE}/{sid}/finish", json=finish_payload()).status_code == 409
    assert client.post(f"{BASE}/{sid}/pause").status_code == 409
    assert client.post(f"{BASE}/{sid}/distractions", json={"note": "late"}).status_code == 409
    assert client.get(f"{BASE}/current").json() is None


def test_update_intention_and_notes(client: TestClient, clock: FakeClock) -> None:
    sid = client.post(BASE, json=start_payload()).json()["id"]
    r = client.patch(f"{BASE}/{sid}", json={"intention": "Finish 5", "notes": "slow start"})
    assert r.status_code == 200
    assert r.json()["intention"] == "Finish 5" and r.json()["notes"] == "slow start"
    assert client.patch(f"{BASE}/{sid}", json={"intention": ""}).status_code == 422
    client.post(f"{BASE}/{sid}/finish", json=finish_payload())
    r = client.patch(f"{BASE}/{sid}", json={"notes": None})
    assert r.status_code == 200 and r.json()["notes"] is None


def test_finish_validation(client: TestClient, clock: FakeClock) -> None:
    sid = client.post(BASE, json=start_payload()).json()["id"]
    too_high = finish_payload(focus_rating=6)
    assert client.post(f"{BASE}/{sid}/finish", json=too_high).status_code == 422
    assert client.post(f"{BASE}/{sid}/finish", json={"outcome": "done"}).status_code == 422
    early = finish_payload(ended_at="2026-10-26T09:00:00Z")
    r = client.post(f"{BASE}/{sid}/finish", json=early)
    assert r.status_code == 422 and "ended_at" in r.json()["detail"]
    assert client.get(f"{BASE}/{sid}").json()["state"] == "running"
    ok = client.post(f"{BASE}/{sid}/finish", json=finish_payload(ended_at="2026-10-26T10:33:00Z"))
    assert ok.status_code == 200 and ok.json()["actual_minutes"] == 33


def test_current_distractions_hotkey_endpoint(client: TestClient, clock: FakeClock) -> None:
    r = client.post(f"{BASE}/current/distractions", json={"note": "twitter"})
    assert r.status_code == 404
    sid = client.post(BASE, json=start_payload()).json()["id"]
    r = client.post(f"{BASE}/current/distractions", json={"note": "twitter"})
    assert r.status_code == 201 and r.json()["session_id"] == sid
    blank = client.post(f"{BASE}/current/distractions", json={"note": ""})
    assert blank.status_code == 201 and blank.json()["note"] == "distraction"  # one keystroke
    client.post(f"{BASE}/{sid}/pause")
    assert client.post(f"{BASE}/current/distractions", json={"note": "still"}).status_code == 201
    assert len(client.get(f"{BASE}/{sid}").json()["distractions"]) == 3


def test_404_for_unknown_ids(client: TestClient, clock: FakeClock) -> None:
    assert client.get(f"{BASE}/999").status_code == 404
    assert client.patch(f"{BASE}/999", json={"notes": "x"}).status_code == 404
    assert client.post(f"{BASE}/999/pause").status_code == 404
    assert client.post(f"{BASE}/999/resume").status_code == 404
    assert client.post(f"{BASE}/999/distractions", json={"note": "x"}).status_code == 404
    assert client.post(f"{BASE}/999/finish", json=finish_payload()).status_code == 404


def _finish_one(client: TestClient, clock: FakeClock, track: str, minutes: int, rating: int) -> int:
    sid = client.post(BASE, json=start_payload(track_key=track)).json()["id"]
    clock.advance(minutes=minutes)
    r = client.post(f"{BASE}/{sid}/finish", json=finish_payload(focus_rating=rating))
    assert r.status_code == 200, r.text
    return int(sid)


def test_today_summary_endpoint(client: TestClient, clock: FakeClock) -> None:
    _finish_one(client, clock, "probability", 50, 4)
    _finish_one(client, clock, "leetcode", 30, 2)
    running = client.post(BASE, json=start_payload(track_key="dsp")).json()["id"]
    r = client.get(f"{BASE}/today")
    assert r.status_code == 200
    body = r.json()
    assert body["day_key"] == "2026-10-26"
    assert body["focus_minutes"] == 80 and body["sessions"] == 2
    assert body["by_track"] == [
        {"track_key": "probability", "minutes": 50, "sessions": 1},
        {"track_key": "leetcode", "minutes": 30, "sessions": 1},
    ]
    assert body["distractions"] == 0 and body["avg_focus_rating"] == 3.0
    assert body["current_session_id"] == running
    assert body["target_minutes"] == 300  # seeded pref
    other = client.get(f"{BASE}/today", params={"day_key": "2026-10-25"}).json()
    assert other["focus_minutes"] == 0 and other["current_session_id"] == running
    assert client.get(f"{BASE}/today", params={"day_key": "26-10-2026"}).status_code == 422
    assert client.get(f"{BASE}/today", params={"day_key": "2026-13-45"}).status_code == 422


def test_list_sessions_range(client: TestClient, clock: FakeClock) -> None:
    clock.set(clock.now.replace(day=25))
    yesterday = _finish_one(client, clock, "probability", 10, 3)
    clock.set(clock.now.replace(day=26))
    today = _finish_one(client, clock, "leetcode", 10, 3)
    default = client.get(BASE)
    assert default.status_code == 200 and [s["id"] for s in default.json()] == [today]
    both = client.get(BASE, params={"start": "2026-10-25", "end": "2026-10-26"}).json()
    assert [s["id"] for s in both] == [yesterday, today]
    only_end = client.get(BASE, params={"end": "2026-10-25"}).json()
    assert [s["id"] for s in only_end] == [yesterday]
    since = client.get(BASE, params={"start": "2026-10-25"}).json()
    assert [s["id"] for s in since] == [yesterday, today]
    assert client.get(BASE, params={"start": "2026-10-27", "end": "2026-10-26"}).status_code == 422
    assert client.get(BASE, params={"start": "yesterday"}).status_code == 422


def test_heatmap_endpoint(client: TestClient, clock: FakeClock) -> None:
    _finish_one(client, clock, "probability", 50, 4)  # Mon 10:00
    clock.set(clock.now.replace(day=27, hour=15, minute=0))
    _finish_one(client, clock, "leetcode", 20, 2)  # Tue 15:00
    clock.set(MONDAY_10)  # back to Monday: the default window is 28 days ending today
    r = client.get(f"{BASE}/heatmap")  # so Tuesday's session is in the future and excluded
    assert r.status_code == 200
    assert r.json() == [{"dow": 0, "hour": 10, "minutes": 50, "sessions": 1, "avg_rating": 4.0}]
    r = client.get(f"{BASE}/heatmap", params={"start": "2026-10-26", "end": "2026-10-27"})
    assert [(c["dow"], c["hour"], c["minutes"]) for c in r.json()] == [(0, 10, 50), (1, 15, 20)]
    assert client.get(f"{BASE}/heatmap", params={"start": "bad"}).status_code == 422
