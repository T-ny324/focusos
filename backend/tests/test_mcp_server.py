"""The tutor MCP tools, driven through the SDK's call path (argument validation included) with the
HTTP layer routed into the FastAPI test app. Guards the `tutor_session_id` contract: Claude Desktop
dropped a tool argument named `session_id`, so the tools must not require it and must default to
the open session."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from backend import mcp_server


@pytest.fixture
def tools(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Point the MCP server's HTTP helper at the in-process test app."""
    monkeypatch.setattr(
        mcp_server, "_http", lambda: TestClient(client.app, base_url="http://testserver/api/")
    )
    assert (
        client.post("/api/tutor/topics", json={"area": "Prob", "name": "Bayes"}).status_code == 201
    )
    return client


def call(name: str, **args: Any) -> dict[str, Any]:
    res = asyncio.run(mcp_server.server.call_tool(name, args))
    assert isinstance(res, CallToolResult) and not res.is_error, res
    data = res.structured_content
    assert isinstance(data, dict), data
    return data


ATTEMPT = {
    "area": "Prob",
    "topic": "Bayes",
    "item": "Two children",
    "result": "correct",
    "hint_rung": 0,
    "target_seconds": 300,
}


def test_tool_schemas_use_tutor_session_id() -> None:
    by_name = {t.name: t for t in asyncio.run(mcp_server.server.list_tools())}
    for name in ("log_attempt", "end_session"):
        props = by_name[name].input_schema["properties"]
        assert "tutor_session_id" in props and "session_id" not in props, name
        assert "tutor_session_id" not in by_name[name].input_schema.get("required", []), name
    assert "session_id" not in by_name["start_session"].input_schema["properties"]


def test_log_attempt_without_id_uses_open_session(tools: TestClient) -> None:
    with pytest.raises(ToolError, match="no tutor session is open"):
        call("log_attempt", **ATTEMPT)

    started = call("start_session", mode="drill_prob", goal="g")
    sid = started["tutor_session_id"]
    assert "session_id" not in started

    logged = call("log_attempt", **ATTEMPT)  # no tutor_session_id at all
    assert logged["tutor_session_id"] == sid and logged["interval_days"] == 5
    explicit = call("log_attempt", tutor_session_id=sid, **ATTEMPT)
    assert explicit["tutor_session_id"] == sid
    assert tools.get(f"/api/tutor/sessions/{sid}").json()["ended_at"] is None
    assert {
        a["session_id"] for a in tools.get("/api/tutor/attempts/due?as_of=2999-01-01").json()
    } == {sid}

    ended = call("end_session", gains="g", habits_observed="h", next_session_plan=["p"])
    assert ended["tutor_session_id"] == sid and ended["ended_at"] and ended["attempts"] == 2
    with pytest.raises(ToolError, match="no tutor session is open"):
        call("end_session", gains="g", habits_observed="h", next_session_plan=[])
    with pytest.raises(ToolError, match="no tutor session is open"):
        call("log_attempt", **ATTEMPT)
    with pytest.raises(ToolError, match="already ended"):
        call("log_attempt", tutor_session_id=sid, **ATTEMPT)
