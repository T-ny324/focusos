"""Endpoints through the app. The lifespan seeds the 12 tracks, 5 habits and prefs and registers
the planner's SessionCompleted handler, so finishing a session over HTTP completes its block."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from backend.modules.planner.tests.conftest import DAY, FakeClock, block

PLAN = "/api/planner/plan"


def _put(client: TestClient, *blocks: dict[str, Any], **extra: Any) -> Any:
    return client.put(PLAN, json={"blocks": list(blocks), **extra})


def test_status_reports_implemented(client: TestClient) -> None:
    response = client.get("/api/planner/_status")
    assert response.status_code == 200
    assert response.json() == {"module": "planner", "milestone": "M1", "implemented": True}


def test_plan_round_trip(client: TestClient, clock: FakeClock) -> None:
    assert client.get(PLAN).json() is None
    response = _put(
        client,
        block("10:30", "11:00", "leetcode"),
        block("09:00", "10:30", place="desk", action="do set 3"),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["day_key"] == DAY and body["status"] == "draft" and body["source"] == "manual"
    assert body["available_minutes"] == 480 and body["planned_minutes"] == 120
    assert [b["start_time"] for b in body["blocks"]] == ["09:00:00", "10:30:00"]
    assert [b["order"] for b in body["blocks"]] == [0, 1]
    first = body["blocks"][0]
    assert first["implementation_intention"] == "At 09:00 I will do set 3 at desk"
    assert first["planned_minutes"] == 90 and first["status"] == "planned"
    assert first["review_item_ids"] == [] and first["session_id"] is None
    assert client.get(PLAN, params={"day_key": DAY}).json() == body
    assert client.get(PLAN, params={"day_key": "2026-10-27"}).json() is None

    edited = _put(client, {**first, "action": "do set 4"}).json()
    assert edited["id"] == body["id"] and len(edited["blocks"]) == 1
    assert edited["blocks"][0]["id"] == first["id"]
    assert edited["blocks"][0]["implementation_intention"] == "At 09:00 I will do set 4 at desk"


def test_plan_validation_errors(client: TestClient, clock: FakeClock) -> None:
    assert _put(client, block("10:00", "09:00")).status_code == 422
    assert _put(client, block("09:00", "10:00", "nope")).status_code == 404
    assert _put(client, {**block("09:00", "10:00"), "id": 999}).status_code == 404
    assert _put(client, block("09:00", "10:00", action="")).status_code == 422
    assert _put(client, block("09:00", "10:00"), day_key="2026-13-45").status_code == 422
    assert client.get(PLAN, params={"day_key": "nope"}).status_code == 422
    assert client.get(PLAN, params={"day_key": "2026-13-45"}).status_code == 422
    assert client.get(PLAN).json() is None


def test_next_start_and_finish_flow(client: TestClient, clock: FakeClock) -> None:
    plan = _put(client, block("10:30", "11:30"), block("12:00", "13:00", "fpga")).json()
    first, second = plan["blocks"]
    nxt = client.get("/api/planner/next").json()
    assert nxt["block"]["id"] == first["id"]
    assert nxt["starts_in_minutes"] == 30 and nxt["is_overdue"] is False

    response = client.post(f"/api/planner/blocks/{first['id']}/start")
    assert response.status_code == 200, response.text
    started = response.json()
    assert started["status"] == "active" and started["session_id"] is not None
    current = client.get("/api/sessions/current").json()
    assert current["id"] == started["session_id"]
    assert current["plan_block_id"] == first["id"] and current["intention"] == first["action"]
    assert current["planned_minutes"] == 60 and current["preset"]["kind"] == "pomodoro"

    assert client.post(f"/api/planner/blocks/{second['id']}/start").status_code == 409
    assert client.post(f"/api/planner/blocks/{first['id']}/start").status_code == 409
    skip = client.post(f"/api/planner/blocks/{first['id']}/skip", json={"reason": "tired"})
    assert skip.status_code == 409
    assert client.post("/api/planner/blocks/999/start").status_code == 404

    clock.advance(minutes=50)
    finish = client.post(
        f"/api/sessions/{started['session_id']}/finish",
        json={"focus_rating": 4, "outcome": "done"},
    )
    assert finish.status_code == 200, finish.text
    body = client.get(PLAN).json()
    assert body["blocks"][0]["status"] == "done" and body["blocks"][0]["actual_minutes"] == 50
    assert body["status"] == "active"
    nxt = client.get("/api/planner/next").json()
    assert nxt["block"]["id"] == second["id"] and nxt["starts_in_minutes"] == 70
    assert client.get("/api/planner/next", params={"day_key": "2026-10-27"}).json() == {
        "block": None,
        "starts_in_minutes": None,
        "is_overdue": False,
    }
    assert client.get("/api/planner/next", params={"day_key": "nope"}).status_code == 422


def test_skip_and_smallest_next_action(client: TestClient, clock: FakeClock) -> None:
    plan = _put(client, block("10:30", "11:30", place="desk"), block("12:00", "13:00")).json()
    first, second = plan["blocks"]
    response = client.post(
        f"/api/planner/blocks/{second['id']}/skip",
        json={"reason": "avoided", "note": "dreading it"},
    )
    assert response.status_code == 200, response.text
    skipped = response.json()
    assert skipped["status"] == "skipped" and skipped["skip_reason"] == "avoided"
    assert skipped["skip_note"] == "dreading it"
    again = client.post(f"/api/planner/blocks/{second['id']}/skip", json={"reason": "avoided"})
    assert again.status_code == 409
    bad = client.post(f"/api/planner/blocks/{second['id']}/skip", json={"reason": "lazy"})
    assert bad.status_code == 422
    assert client.post("/api/planner/blocks/999/skip", json={"reason": "tired"}).status_code == 404

    response = client.post(
        f"/api/planner/blocks/{first['id']}/smallest", json={"text": "open the PDF", "minutes": 3}
    )
    assert response.status_code == 200, response.text
    new = response.json()
    assert new["status"] == "active" and new["planned_minutes"] == 3
    assert new["start_time"] == "10:00:00" and new["end_time"] == "10:03:00"
    assert new["place"] == "desk" and new["preset"] == "free" and new["track_key"] == "probability"
    assert new["implementation_intention"] == "At 10:00 I will open the PDF at desk"
    assert client.get("/api/sessions/current").json()["id"] == new["session_id"]
    body = client.get(PLAN).json()
    assert [b["id"] for b in body["blocks"]] == [new["id"], first["id"], second["id"]]
    assert body["blocks"][1]["status"] == "planned"

    conflict = client.post(f"/api/planner/blocks/{first['id']}/smallest", json={"text": "x"})
    assert conflict.status_code == 409
    assert len(client.get(PLAN).json()["blocks"]) == 3
    assert client.post("/api/planner/blocks/999/smallest", json={"text": "x"}).status_code == 404
    invalid = client.post(
        f"/api/planner/blocks/{first['id']}/smallest", json={"text": "x", "minutes": 0}
    )
    assert invalid.status_code == 422


def test_mvd_endpoint(client: TestClient, clock: FakeClock) -> None:
    response = client.get("/api/planner/mvd")
    assert response.status_code == 200
    body = response.json()
    assert body["day_key"] == DAY and body["met"] is False
    assert [r["label"] for r in body["requirements"]] == [
        "3 probability questions",
        "1 leetcode question",
        "all habits checked",
    ]
    assert body["requirements"][2]["target"] == 5  # the five seeded habits
    assert client.get("/api/planner/mvd", params={"day_key": "nope"}).status_code == 422


def test_stats_endpoint_defaults_to_the_last_week(client: TestClient, clock: FakeClock) -> None:
    plan = _put(client, block("09:00", "10:00"), block("10:00", "11:00")).json()
    skip = client.post(
        f"/api/planner/blocks/{plan['blocks'][0]['id']}/skip", json={"reason": "interrupted"}
    )
    assert skip.status_code == 200
    response = client.get("/api/planner/stats")
    assert response.status_code == 200
    body = response.json()
    assert body["start"] == "2026-10-20" and body["end"] == DAY
    assert (body["planned"], body["done"], body["partial"], body["skipped"]) == (2, 0, 0, 1)
    assert body["completion_rate"] == 0.0 and body["planned_minutes"] == 120
    assert body["top_skip_reasons"] == [["interrupted", 1]]
    bad_range = client.get("/api/planner/stats", params={"start": DAY, "end": "2026-10-20"})
    assert bad_range.status_code == 422
    assert client.get("/api/planner/stats", params={"start": "2026-13-45"}).status_code == 422
    assert client.get("/api/planner/stats", params={"start": "nope"}).status_code == 422
    yesterday = client.get(
        "/api/planner/stats", params={"start": "2026-10-25", "end": "2026-10-25"}
    ).json()
    assert yesterday["planned"] == 0 and yesterday["completion_rate"] == 0.0


def test_generate_is_not_mounted(client: TestClient) -> None:
    assert client.post("/api/planner/generate", json={}).status_code in (404, 405)
