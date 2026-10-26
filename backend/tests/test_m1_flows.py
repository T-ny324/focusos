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


def test_abandoned_session_needs_no_rating_and_returns_block_to_planned(client: TestClient) -> None:
    plan = _plan(client)
    first = plan["blocks"][0]
    started = _json(client.post(f"/api/planner/blocks/{first['id']}/start"))
    sid = started["session_id"]
    # done without a rating is refused; abandoned without a rating is fine
    assert client.post(f"/api/sessions/{sid}/finish", json={"outcome": "done"}).status_code == 422
    finished = _json(client.post(f"/api/sessions/{sid}/finish", json={"outcome": "abandoned"}))
    assert finished["focus_rating"] is None
    blocks = _json(client.get("/api/planner/plan"))["blocks"]
    assert blocks[0]["status"] == "planned" and blocks[0]["session_id"] is None
    stats = _json(client.get("/api/planner/stats"))
    assert stats["done"] == 0 and stats["partial"] == 0 and stats["completion_rate"] == 0.0


def test_proposal_decision_is_atomic_against_a_stale_session(client: TestClient) -> None:
    import pytest

    from backend.core.db import session_factory
    from backend.modules.agents.models import Proposal
    from backend.modules.agents.schemas import DecideRequest
    from backend.modules.agents.service import AgentsService, ProposalStateError

    plan = _plan(client)
    stuck = plan["blocks"][1]
    _json(client.post(f"/api/planner/blocks/{stuck['id']}/skip", json={"reason": "tired"}))
    proposal_id = _json(client.get("/api/agents/proposals?status=proposed"))[0]["id"]

    stale = session_factory()()
    fresh = session_factory()()
    try:
        assert stale.get(Proposal, proposal_id) is not None  # loaded while still proposed
        AgentsService(fresh).decide(proposal_id, DecideRequest(accept=False))
        with pytest.raises(ProposalStateError, match="already rejected"):
            AgentsService(stale).decide(proposal_id, DecideRequest(accept=True))
    finally:
        stale.close()
        fresh.close()
    # nothing was applied: the plan has only the two original blocks
    assert len(_json(client.get("/api/planner/plan"))["blocks"]) == 2


def test_sessions_by_track_and_future_habit_check(client: TestClient) -> None:
    day = _day(client)
    sid = _json(
        client.post(
            "/api/sessions",
            json={"track_key": "leetcode", "intention": "two-sum", "preset": {"kind": "pomodoro"}},
        )
    )["id"]
    _json(client.post(f"/api/sessions/{sid}/finish", json={"focus_rating": 3, "outcome": "done"}))
    by_track = _json(client.get(f"/api/sessions/by-track?start={day}&end={day}"))
    assert by_track == [{"track_key": "leetcode", "minutes": 1, "sessions": 1}]
    habit_id = _json(client.get("/api/habits"))[0]["id"]
    assert (
        client.post(f"/api/habits/{habit_id}/check", json={"day_key": "2099-01-01"}).status_code
        == 422
    )


def test_copy_plan_to_next_day_keeps_structure_not_history(client: TestClient) -> None:
    day = _day(client)
    plan = _plan(client)
    first = plan["blocks"][0]
    _json(client.post(f"/api/planner/blocks/{first['id']}/skip", json={"reason": "tired"}))
    tomorrow = _json(
        client.post(
            "/api/planner/plan/copy", json={"from_day_key": day, "to_day_key": "2099-01-02"}
        )
    )
    assert tomorrow["day_key"] == "2099-01-02" and tomorrow["status"] == "draft"
    assert [(b["start_time"], b["action"], b["status"]) for b in tomorrow["blocks"]] == [
        ("09:00:00", "TradingInterview set 3 Q1-Q5", "planned"),
        ("10:00:00", "UART receiver in Verilog", "planned"),
    ]
    assert all(b["skip_reason"] is None and b["session_id"] is None for b in tomorrow["blocks"])
    # copying again appends (the target's planned blocks are kept); replace drops them first
    again = _json(
        client.post(
            "/api/planner/plan/copy", json={"from_day_key": day, "to_day_key": "2099-01-02"}
        )
    )
    assert len(again["blocks"]) == 4
    replaced = _json(
        client.post(
            "/api/planner/plan/copy",
            json={"from_day_key": day, "to_day_key": "2099-01-02", "replace": True},
        )
    )
    assert len(replaced["blocks"]) == 2
    assert (
        client.post(
            "/api/planner/plan/copy", json={"from_day_key": "2000-01-01", "to_day_key": day}
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/planner/plan/copy", json={"from_day_key": day, "to_day_key": day}
        ).status_code
        == 422
    )


def test_delete_plan_refuses_while_a_block_is_active(client: TestClient) -> None:
    day = _day(client)
    plan = _plan(client)
    started = _json(client.post(f"/api/planner/blocks/{plan['blocks'][0]['id']}/start"))
    assert client.delete(f"/api/planner/plan?day_key={day}").status_code == 409
    _json(
        client.post(f"/api/sessions/{started['session_id']}/finish", json={"outcome": "abandoned"})
    )
    assert client.delete(f"/api/planner/plan?day_key={day}").status_code == 204
    assert _json(client.get("/api/planner/plan")) is None
    assert client.delete(f"/api/planner/plan?day_key={day}").status_code == 404
