"""Endpoints through the app (`client` fixture: lifespan registers events, seeds tracks/habits)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.core.domain_events import BlockSkipped
from backend.core.events import bus
from backend.core.types import BlockStatus, SkipReason
from backend.modules.agents.tests.conftest import (
    DAY,
    FakePlanner,
    FakeProvider,
    UseProvider,
    make_block,
    make_plan,
)


def skipped_block(fake_planner: type[FakePlanner], reason: SkipReason) -> None:
    fake_planner.plan = make_plan([make_block(7, status=BlockStatus.SKIPPED, skip_reason=reason)])


def test_status_and_provider(client: TestClient) -> None:
    assert client.get("/api/agents/_status").json() == {
        "module": "agents",
        "milestone": "M1",
        "implemented": True,
    }
    r = client.get("/api/agents/provider")
    assert r.status_code == 200
    assert r.json() == {
        "provider": "none",
        "model": None,
        "available": False,
        "detail": "no LLM configured; agents use their rule-based path",
    }


def test_run_list_decide_flow(client: TestClient, fake_planner: type[FakePlanner]) -> None:
    skipped_block(fake_planner, SkipReason.UNCLEAR)
    body = {"agent": "coach", "context": {"day_key": DAY, "block_id": 7}}
    r = client.post("/api/agents/run", json=body)
    assert r.status_code == 201, r.text
    run = r.json()
    assert (run["agent"], run["provider"], run["model"], run["prompt_version"]) == (
        "coach",
        "none",
        None,
        "v2",
    )
    assert run["error"] is None and run["output_raw"] is None and run["duration_ms"] >= 0
    proposal = run["proposal"]
    assert proposal["kind"] == "next_action" and proposal["status"] == "proposed"
    assert proposal["title"] == "2-minute version — FPGA self-study"  # seeded track name
    assert proposal["payload"]["text"].startswith("Write one line describing what 'done'")
    assert proposal["payload"]["source"] == "rule" and proposal["run_id"] == run["id"]

    runs = client.get("/api/agents/runs", params={"agent": "coach", "limit": 10}).json()
    assert [x["id"] for x in runs] == [run["id"]]
    assert client.get("/api/agents/runs", params={"agent": "review"}).json() == []
    assert [p["id"] for p in client.get("/api/agents/proposals").json()] == [proposal["id"]]

    edited = {**proposal["payload"], "text": "Open the spec."}
    r = client.post(
        f"/api/agents/proposals/{proposal['id']}/decide",
        json={"accept": True, "edited_payload": edited},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "applied" and r.json()["applied_at"] is not None
    assert r.json()["payload"]["text"] == "Open the spec."
    [(block_id, action)] = fake_planner.calls
    assert block_id == 7 and action.text == "Open the spec."

    assert client.get("/api/agents/proposals").json() == []
    everything = client.get("/api/agents/proposals", params={"status": "all"}).json()
    assert [p["status"] for p in everything] == ["applied"]
    applied = client.get("/api/agents/proposals", params={"status": "applied"}).json()
    assert [p["id"] for p in applied] == [proposal["id"]]
    r = client.post(f"/api/agents/proposals/{proposal['id']}/decide", json={"accept": False})
    assert r.status_code == 409 and "already applied" in r.json()["detail"]
    r = client.post("/api/agents/proposals/999/decide", json={"accept": False})
    assert r.status_code == 404


def test_reject_through_the_api(client: TestClient, fake_planner: type[FakePlanner]) -> None:
    skipped_block(fake_planner, SkipReason.AVOIDED)
    body = {"agent": "coach", "context": {"day_key": DAY, "block_id": 7}}
    proposal = client.post("/api/agents/run", json=body).json()["proposal"]
    r = client.post(f"/api/agents/proposals/{proposal['id']}/decide", json={"accept": False})
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    assert r.json()["decided_at"] is not None and fake_planner.calls == []


def test_run_errors(client: TestClient, fake_planner: type[FakePlanner]) -> None:
    r = client.post("/api/agents/run", json={"agent": "planner"})
    assert r.status_code == 501 and r.json()["detail"] == "planner agent: M4"
    body = {"agent": "coach", "context": {"day_key": DAY, "block_id": 7}}
    r = client.post("/api/agents/run", json=body)  # no plan
    assert r.status_code == 422 and "block 7" in r.json()["detail"]
    assert client.post("/api/agents/run", json={"agent": "nope"}).status_code == 422
    assert client.get("/api/agents/proposals", params={"status": "bogus"}).status_code == 422
    assert client.get("/api/agents/runs", params={"limit": 0}).status_code == 422
    assert client.get("/api/agents/runs").json() == []


def test_run_observation_defaults_to_today(
    client: TestClient, fake_planner: type[FakePlanner]
) -> None:
    r = client.post("/api/agents/run", json={"agent": "coach"})
    assert r.status_code == 201, r.text
    proposal = r.json()["proposal"]
    assert proposal["kind"] == "observation"
    assert proposal["payload"]["facts"]["habits_total"] == 5  # seeded habits
    assert proposal["payload"]["text"] == "Focus 0 of 300 min; 0 questions logged; 0/5 habits."


def test_run_with_llm_provider_through_the_api(
    client: TestClient, fake_planner: type[FakePlanner], use_provider: UseProvider
) -> None:
    use_provider(FakeProvider('{"text": "Open the testbench, run it once."}'))
    skipped_block(fake_planner, SkipReason.OTHER)
    body = {"agent": "coach", "context": {"day_key": DAY, "block_id": 7}}
    run = client.post("/api/agents/run", json=body).json()
    assert (run["provider"], run["model"]) == ("fake", "fake-1")
    assert run["proposal"]["payload"]["source"] == "llm"
    assert run["proposal"]["payload"]["text"] == "Open the testbench, run it once."
    info = client.get("/api/agents/provider").json()
    assert (info["provider"], info["available"], info["detail"]) == ("fake", True, None)


def test_skip_event_through_the_app_creates_a_proposal(
    client: TestClient, fake_planner: type[FakePlanner]
) -> None:
    """The app lifespan registered this module's handlers; a BlockSkipped lands as a proposal."""
    skipped_block(fake_planner, SkipReason.AVOIDED)
    bus.publish(
        BlockSkipped(
            block_id=7,
            plan_id=1,
            track_key="fpga",
            reason=SkipReason.AVOIDED,
            note=None,
            planned_minutes=50,
            day_key=DAY,
        )
    )
    proposals = client.get("/api/agents/proposals").json()
    assert len(proposals) == 1 and proposals[0]["kind"] == "next_action"
    assert proposals[0]["payload"]["text"].startswith("The 2-minute version")
