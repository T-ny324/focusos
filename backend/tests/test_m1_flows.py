"""Cross-module M1 flows through the HTTP API (the acceptance day, compressed)."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient


def _json(resp: Any) -> Any:
    assert resp.status_code < 400, (resp.status_code, resp.text)
    return resp.json()


def _day(client: TestClient) -> str:
    return str(_json(client.get("/api/health"))["day_key"])


def _plan(client: TestClient) -> dict[str, Any]:
    day = _day(client)
    return dict(
        _json(
            client.put(
                "/api/planner/plan",
                json={
                    "day_key": day,
                    "blocks": [
                        {
                            "start_time": "09:00",
                            "end_time": "09:50",
                            "track_key": "probability",
                            "action": "TradingInterview set 3 Q1-Q5",
                            "place": "desk",
                        },
                        {
                            "start_time": "10:00",
                            "end_time": "10:50",
                            "track_key": "fpga",
                            "action": "UART receiver in Verilog",
                        },
                    ],
                },
            )
        )
    )


def test_start_block_creates_session_and_finish_marks_block_done(client: TestClient) -> None:
    plan = _plan(client)
    first, second = plan["blocks"]
    assert (
        first["implementation_intention"] == "At 09:00 I will TradingInterview set 3 Q1-Q5 at desk"
    )

    nxt = _json(client.get("/api/planner/next"))
    assert nxt["block"]["id"] == first["id"]

    started = _json(client.post(f"/api/planner/blocks/{first['id']}/start"))
    assert started["status"] == "active" and started["session_id"]
    current = _json(client.get("/api/sessions/current"))
    assert current["plan_block_id"] == first["id"]
    assert current["intention"] == first["action"]

    # one session at a time: starting another block is refused and the block stays planned
    assert client.post(f"/api/planner/blocks/{second['id']}/start").status_code == 409
    assert _json(client.get("/api/planner/plan"))["blocks"][1]["status"] == "planned"

    # distraction via the OS-hotkey endpoint never stops the timer
    _json(client.post("/api/sessions/current/distractions", json={"note": "checked phone"}))
    assert _json(client.get("/api/sessions/current"))["state"] == "running"

    finished = _json(
        client.post(
            f"/api/sessions/{current['id']}/finish",
            json={"focus_rating": 4, "outcome": "done", "interruptions": 1},
        )
    )
    assert finished["state"] == "finished"
    blocks = _json(client.get("/api/planner/plan"))["blocks"]
    assert blocks[0]["status"] == "done"
    assert blocks[0]["actual_minutes"] == finished["actual_minutes"]
    summary = _json(client.get("/api/sessions/today"))
    assert summary["sessions"] == 1 and summary["distractions"] == 1


def test_skip_triggers_coach_proposal_and_accepting_inserts_smallest_action(
    client: TestClient,
) -> None:
    plan = _plan(client)
    stuck = plan["blocks"][1]
    skipped = _json(
        client.post(f"/api/planner/blocks/{stuck['id']}/skip", json={"reason": "avoided"})
    )
    assert skipped["status"] == "skipped" and skipped["skip_reason"] == "avoided"

    proposals = _json(client.get("/api/agents/proposals?status=proposed"))
    assert len(proposals) == 1
    proposal = proposals[0]
    assert proposal["kind"] == "next_action" and proposal["payload"]["block_id"] == stuck["id"]
    assert "UART receiver in Verilog" in proposal["payload"]["text"]

    decided = _json(
        client.post(f"/api/agents/proposals/{proposal['id']}/decide", json={"accept": True})
    )
    assert decided["status"] == "applied", decided["error"]
    blocks = _json(client.get("/api/planner/plan"))["blocks"]
    actions = [(b["status"], b["planned_minutes"]) for b in blocks]
    assert ("planned", 5) in actions  # the 2-minute version sits before the skipped block
    assert blocks[-1]["status"] == "skipped"
    # a proposal can only be decided once
    assert (
        client.post(
            f"/api/agents/proposals/{proposal['id']}/decide", json={"accept": False}
        ).status_code
        == 409
    )


def test_mvd_and_shutdown_observation(client: TestClient) -> None:
    for outcome in ("solved", "failed"):
        _json(
            client.post(
                "/api/practice/questions",
                json={
                    "kind": "probability",
                    "source": "Green book",
                    "topics": ["Conditional Prob"],
                    "difficulty": 3,
                    "outcome": outcome,
                    "time_minutes": 6,
                },
            )
        )
    mvd = _json(client.get("/api/planner/mvd"))
    assert mvd["met"] is False
    by_label = {r["label"]: r for r in mvd["requirements"]}
    assert by_label["3 probability questions"]["actual"] == 2

    _json(
        client.post(
            "/api/review/day/shutdown",
            json={
                "rating": 3,
                "lesson": "start before checking phone",
                "top3_tomorrow": ["Q1-5", "UART", "apply x2"],
            },
        )
    )
    proposals = _json(client.get("/api/agents/proposals?status=proposed"))
    kinds = [p["kind"] for p in proposals]
    assert "observation" in kinds
    observation = next(p for p in proposals if p["kind"] == "observation")
    assert "2 questions" in observation["payload"]["text"]
    runs = _json(client.get("/api/agents/runs"))
    assert runs and runs[0]["provider"] == "none" and runs[0]["prompt_version"] == "v1"
