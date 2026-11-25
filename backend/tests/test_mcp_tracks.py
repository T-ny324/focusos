"""The learning-track MCP tools, driven through the SDK's call path with the HTTP layer routed
into the FastAPI test app (seeded: 8 tracks, 69 topics)."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from backend import mcp_server

LC = "leetcode-neetcode-150"


@pytest.fixture
def tools(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(
        mcp_server, "_http", lambda: TestClient(client.app, base_url="http://testserver/api/")
    )
    return client


def call(tool: str, **args: Any) -> Any:
    res = asyncio.run(mcp_server.server.call_tool(tool, args))
    assert isinstance(res, CallToolResult) and not res.is_error, res
    data = res.structured_content
    assert isinstance(data, dict), data
    return data.get("result", data) if set(data) == {"result"} else data


def test_tool_list_and_schemas() -> None:
    by_name = {t.name: t for t in asyncio.run(mcp_server.server.list_tools())}
    assert len(by_name) == 31
    for name in (
        "list_tracks",
        "add_track",
        "update_track",
        "archive_track",
        "restore_track",
        "move_topic",
        "archive_topic",
        "restore_topic",
    ):
        assert name in by_name, name
    props = by_name["log_attempt"].input_schema["properties"]
    assert "track" in props and "area" not in props
    assert "track" not in by_name["log_attempt"].input_schema.get("required", [])
    assert "area" not in by_name["add_topic"].input_schema["properties"]
    assert "include_archived" in by_name["get_mastery"].input_schema["properties"]
    assert "include_archived" in by_name["get_due_items"].input_schema["properties"]
    assert "include_archived" in by_name["get_stats"].input_schema["properties"]
    assert "learning_track" in by_name["update_block"].input_schema["properties"]


def test_tracks_and_topics_round_trip(tools: TestClient) -> None:
    tracks = call("list_tracks")
    assert [t["slug"] for t in tracks[:2]] == [LC, "ml-from-scratch-numpy"]
    assert all(t["status"] == "active" for t in tracks)

    rust = call("add_track", name="Rust", description="d", plan_track_key="leetcode")
    assert rust["slug"] == "rust" and rust["topics_active"] == 0
    with pytest.raises(ToolError, match="unknown track 'nope'"):
        call("add_topic", track="nope", topic="x")
    topic = call("add_topic", track="Rust", topic="Ownership")
    assert topic["track"] == "rust" and topic["archived"] is False
    moved = call("move_topic", topic="ownership", new_track=LC)
    assert moved["track"] == LC
    assert call("update_track", track="rust", weight=2.0, target_level=3)["weight"] == 2.0

    archived = call("archive_track", track="rust")
    assert archived["status"] == "archived"
    assert "rust" not in {t["slug"] for t in call("list_tracks")}
    assert "rust" in {t["slug"] for t in call("list_tracks", include_archived=True)}
    assert call("restore_track", track="rust")["status"] == "active"

    call("archive_topic", topic="ownership")
    assert "ownership" not in {t["slug"] for t in call("list_topics", track=LC)}
    assert "ownership" in {t["slug"] for t in call("list_topics", track=LC, include_archived=True)}
    call("start_session", mode="drill_code", goal="g")
    with pytest.raises(ToolError, match=r"restore_topic\('ownership'\)"):
        call(
            "log_attempt",
            topic="ownership",
            item="x",
            result="correct",
            hint_rung=0,
            target_seconds=60,
        )
    assert call("restore_topic", topic="ownership")["archived"] is False
    logged = call(
        "log_attempt",
        topic="ownership",
        item="x",
        result="correct",
        hint_rung=0,
        target_seconds=60,
    )
    assert logged["track"] == LC and "area" not in logged


def test_mastery_due_items_and_stats_default_to_active_tracks(tools: TestClient) -> None:
    call("start_session", mode="drill_prob", goal="g")
    call(
        "log_attempt",
        topic="Conditional/Bayes",
        item="two children",
        result="wrong",
        hint_rung=0,
        target_seconds=60,
    )
    call("update_mastery", topic="Hashing", level=4, track=LC)
    assert {m["slug"] for m in call("get_mastery")} >= {"hashing", "conditional-bayes"}
    assert [d["topic"] for d in call("get_due_items")] == ["Conditional/Bayes"]

    call("archive_track", track="probability-quant")
    assert "conditional-bayes" not in {m["slug"] for m in call("get_mastery")}
    kept = {m["slug"]: m for m in call("get_mastery", include_archived=True)}
    assert kept["conditional-bayes"]["archived"] is True
    assert call("get_due_items") == []
    assert [d["track"] for d in call("get_due_items", include_archived=True)] == [
        "probability-quant"
    ]

    stats = call("get_stats")
    assert set(stats) >= {"overall_progress", "tracks", "attributes", "strengths", "weaknesses"}
    assert "probability-quant" not in {t["track"] for t in stats["tracks"]}
    assert "probability-quant" in {
        t["track"] for t in call("get_stats", include_archived=True)["tracks"]
    }
    lc = next(t for t in stats["tracks"] if t["track"] == LC)
    assert lc["topics_seen"] == 1 and lc["progress"] == pytest.approx(100 / 11, abs=0.1)

    snap = call("save_stats_snapshot", label="t")
    assert snap["overall_progress"] is not None
    assert "probability-quant" not in {t["track"] for t in snap["tracks"]}
    hist = call("get_stats_history", track=LC)
    assert [p["progress"] for p in hist["points"]] == [lc["progress"]]
    assert hist["current"]["track"] == LC
    with pytest.raises(ToolError, match="exactly one of"):
        call("get_stats_history")


def test_day_plans_use_learning_tracks(tools: TestClient) -> None:
    today = tools.get("/api/health").json()["day_key"]
    plan = call(
        "set_day_plan",
        date=today,
        blocks=[
            {
                "start": "09:00",
                "end": "10:00",
                "title": "Hashing drills",
                "topic_slugs": ["hashing"],
            },
            {
                "start": "10:00",
                "end": "11:00",
                "title": "ML learn",
                "learning_track": "ML frameworks (PyTorch)",
            },
            {
                "start": "11:00",
                "end": "12:00",
                "title": "Recall",
                "kind": "review",
                "topic_slugs": ["hashing", "training-loop"],
            },
        ],
    )
    blocks = plan["blocks"]
    assert [b["learning_track"] for b in blocks] == [LC, "ml-frameworks-pytorch", LC]
    assert [b["track_key"] for b in blocks] == ["leetcode", "ml_pipelines", "leetcode"]
    assert blocks[0]["topics"][0]["track"] == LC and blocks[0]["topics"][0]["archived"] is False
    assert plan["totals"]["by_track"] == {LC: 120, "ml-frameworks-pytorch": 60}

    with pytest.raises(ToolError, match=r"\(track ml-frameworks-pytorch\) don't match block track"):
        call(
            "set_day_plan",
            date=today,
            blocks=[
                {
                    "start": "13:00",
                    "end": "14:00",
                    "title": "Mixed study",
                    "topic_slugs": ["hashing", "training-loop"],
                }
            ],
        )
    call("archive_topic", topic="training-loop")
    with pytest.raises(ToolError, match="archived topic"):
        call(
            "update_block",
            block_id=blocks[2]["block_id"],
            topic_slugs=["hashing", "training-loop"],
        )
    updated = call("update_block", block_id=blocks[1]["block_id"], learning_track=LC)
    assert updated["learning_track"] == LC
    view = call("get_day_plan", date=today)
    recall = next(b for b in view["blocks"] if b["title"] == "Recall")
    assert {t["slug"]: t["archived"] for t in recall["topics"]} == {
        "hashing": False,
        "training-loop": True,
    }


def test_topic_tools_accept_names_with_slashes(tools: TestClient) -> None:
    out = call("archive_topic", topic="Conditional/Bayes")
    assert out["slug"] == "conditional-bayes" and out["archived"] is True
    assert call("restore_topic", topic="Conditional/Bayes")["archived"] is False
    moved = call("move_topic", topic="Stack/queue", new_track="C++ (Prinz & Prinz)")
    assert moved["track"] == "c-prinz-prinz"
    call("archive_track", track="C++ (Prinz & Prinz)")
    with pytest.raises(ToolError, match=r"restore_track\('c-prinz-prinz'\)"):
        call("restore_topic", topic="Stack/queue")
    cleared = call("update_track", track="c-prinz-prinz", description="")
    assert cleared["description"] is None


def test_a_learning_track_given_as_track_key_is_understood(tools: TestClient) -> None:
    today = tools.get("/api/health").json()["day_key"]
    plan = call(
        "set_day_plan",
        date=today,
        blocks=[
            {"start": "09:00", "end": "10:00", "title": "ML", "track_key": "ml-frameworks-pytorch"},
            {"start": "10:00", "end": "11:00", "title": "LC", "topic_slugs": ["ml-training-loop"]},
        ],
    )
    first, second = plan["blocks"]
    assert (first["track_key"], first["learning_track"]) == (
        "ml_pipelines",
        "ml-frameworks-pytorch",
    )
    assert second["topics"][0]["slug"] == "training-loop"
    assert second["learning_track"] == "ml-frameworks-pytorch"
    with pytest.raises(ToolError, match="unknown track_key 'nope'; priority tracks"):
        call(
            "set_day_plan",
            date=today,
            blocks=[{"start": "12:00", "end": "13:00", "title": "x", "track_key": "nope"}],
        )
