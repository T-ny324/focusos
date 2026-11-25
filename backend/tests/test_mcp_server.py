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

PROB = "probability-quant"  # plan_track_key probability
CODE = "leetcode-neetcode-150"  # plan_track_key leetcode
ML = "ml-frameworks-pytorch"  # plan_track_key ml_pipelines


@pytest.fixture
def tools(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Point the MCP server's HTTP helper at the in-process test app."""
    monkeypatch.setattr(
        mcp_server, "_http", lambda: TestClient(client.app, base_url="http://testserver/api/")
    )
    # the app seeds seed/tutor.yaml: "Probability (quant)" is a seeded learning track
    assert (
        client.post("/api/tutor/topics", json={"track": PROB, "name": "Bayes"}).status_code == 201
    )
    return client


def call(name: str, **args: Any) -> dict[str, Any]:
    res = asyncio.run(mcp_server.server.call_tool(name, args))
    assert isinstance(res, CallToolResult) and not res.is_error, res
    data = res.structured_content
    assert isinstance(data, dict), data
    return data


ATTEMPT = {
    "track": PROB,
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


SEEDED_KEYS = [
    "probability",
    "maths_stats",
    "programming_dsa",
    "ml_engineering",
    "wifi_scanner",
    "hardware_dsp",
]


def test_stats_tools(tools: TestClient) -> None:
    """The app seeds the six attributes (seed/stats.yaml) at startup; nothing has data yet."""
    stats = call("get_stats")
    assert [a["attribute_key"] for a in stats["attributes"]] == SEEDED_KEYS
    assert all(a["score"] is None and a["basis"] == "no data yet" for a in stats["attributes"])
    assert stats["strengths"] == [] and stats["weaknesses"] == []
    assert all("sources" not in a for a in stats["attributes"])  # kept small for the tutor

    call("start_session", mode="drill_prob", goal="g")
    call("log_attempt", **ATTEMPT)  # Prob topic "Bayes": level 1/4 + one solved practice question
    call("end_session", gains="g", habits_observed="h", next_session_plan=[])
    stats = call("get_stats")
    prob = next(a for a in stats["attributes"] if a["attribute_key"] == "probability")
    assert prob["score"] is not None and 0 < prob["score"] <= 100
    assert "1 attempt" in prob["basis"] and 0 < prob["confidence"] < 1
    assert stats["strengths"] == [
        {"attribute_key": "probability", "name": "Probability", "score": prob["score"]}
    ]
    assert stats["weaknesses"] == []  # only one axis has data

    snap = call("save_stats_snapshot", label="  Baseline  ", note="")
    assert snap["label"] == "Baseline" and snap["trigger"] == "manual"
    values = {v["attribute_key"]: v["score"] for v in snap["values"]}
    assert values["probability"] == prob["score"]
    assert all(values[k] is None for k in SEEDED_KEYS if k != "probability")
    # end_session published TutorSessionEnded, so an automatic snapshot preceded the manual one.
    listed = tools.get("/api/profile/stats/snapshots").json()  # newest first
    assert [s["trigger"] for s in listed] == ["manual", "tutor_session"]
    assert listed[0]["note"] is None and listed[1]["label"] is None

    hist = call("get_stats_history", attribute_key="probability")
    assert [p["score"] for p in hist["points"]] == [prob["score"], prob["score"]]
    assert [p["label"] for p in hist["points"]] == [None, "Baseline"]
    assert hist["current"]["score"] == prob["score"]
    with pytest.raises(ToolError, match="404"):
        call("get_stats_history", attribute_key="nope")
    with pytest.raises(ToolError, match="pass exactly one of attribute_key"):
        call("get_stats_history", attribute_key="  ")


# --- day plans ---------------------------------------------------------------------------

FAR = "2026-12-01"


def _block(start: str, end: str, title: str, **extra: Any) -> dict[str, Any]:
    return {"start": start, "end": end, "title": title, **extra}


def test_day_plan_tools(tools: TestClient) -> None:
    """set_day_plan is idempotent (one plan per date, revision bumps), blocks map titles/kinds,
    links resolve, update/move/carry_over work and a stale revision is refused with the plan."""
    empty = call("get_day_plan", date=FAR)
    assert empty["exists"] is False and empty["blocks"] == [] and empty["date"] == FAR
    assert empty["coverage"]["due_items_total"] == 0 and empty["window"]["from_plan"] is False

    first = call(
        "set_day_plan",
        date=FAR,
        summary="ML day",
        work_window_start="09:30",
        hard_stop="20:30",
        deferred_notes="covariance later",
        blocks=[
            _block(
                "09:30", "10:30", "ML rebuild", learning_track=ML, topic_slugs=["training-loop"]
            ),
            _block("10:30", "11:00", "lunch", kind="meal"),
            _block(
                "11:00", "12:00", "Bayes drill", kind="review", learning_track=PROB, mode="review"
            ),
            _block(
                "21:00", "21:30", "late extra", kind="study", learning_track=CODE, optional=True
            ),
        ],
    )
    assert first["exists"] is True and first["revision"] == 1 and first["source"] == "chat"
    assert first["work_window_start"] == "09:30" and first["hard_stop"] == "20:30"
    assert first["deferred_notes"] == "covariance later"
    kinds = [(b["start"], b["kind"], b["track_key"]) for b in first["blocks"]]
    assert kinds == [
        ("09:30", "study", "ml_pipelines"),  # the ML track's plan_track_key
        ("10:30", "meal", None),
        ("11:00", "review", "probability"),
        ("21:00", "study", "leetcode"),
    ]
    ml = first["blocks"][0]
    assert ml["topics"] == [
        {
            "slug": "training-loop",
            "name": "Training loop",
            "track": ML,
            "level": 0,
            "archived": False,
        }
    ]
    assert any("hard stop" in w for w in first["warnings"])
    assert first["blocks"][3]["after_hard_stop"] is True and first["blocks"][3]["optional"]

    # same date again: still one plan, planned blocks replaced, revision bumped
    second = call(
        "set_day_plan", date=FAR, blocks=[_block("09:00", "10:00", "Only", learning_track=CODE)]
    )
    assert second["revision"] == 2 and [b["title"] for b in second["blocks"]] == ["Only"]
    assert second["summary"] == "ML day"  # header kept when not given
    assert len(tools.get(f"/api/planner/plan?day_key={FAR}").json()["blocks"]) == 1

    with pytest.raises(ToolError, match="revision") as err:
        call("set_day_plan", date=FAR, expected_revision=1, blocks=[_block("09:00", "10:00", "X")])
    assert "Current plan" in str(err.value) and "Only" in str(err.value)
    assert call("get_day_plan", date=FAR)["revision"] == 2  # nothing written

    for bad, match in (
        ([_block("10:00", "09:00", "X")], "422"),
        ([_block("9am", "10:00", "X")], "HH:MM"),
        ([_block("09:00", "10:00", "X", topic_slugs=["nope"])], "nope"),
        ([_block("09:00", "10:00", "X", attempt_ids=[999])], "999"),
        ([_block("09:00", "10:00", "X"), _block("09:30", "10:30", "Y")], "overlap"),
    ):
        with pytest.raises(ToolError, match=match):
            call("set_day_plan", date=FAR, blocks=bad)
    with pytest.raises(ToolError, match="blocks must not be empty"):
        call("set_day_plan", date=FAR, blocks=[])
    with pytest.raises(ToolError, match="60 days"):
        call("set_day_plan", date="2020-01-01", blocks=[_block("09:00", "10:00", "X")])

    only = second["blocks"][0]
    done = call("update_block", block_id=only["block_id"], status="done", status_note="ok")
    assert done["status"] == "done" and done["actual_end"] and done["status_note"] == "ok"
    undone = call("update_block", block_id=only["block_id"], status="planned")
    assert undone["status"] == "planned" and undone["actual_end"] is None
    with pytest.raises(ToolError, match="nothing to update"):
        call("update_block", block_id=only["block_id"])
    renamed = call("update_block", block_id=only["block_id"], title="Renamed", end="10:30")
    assert renamed["title"] == "Renamed" and renamed["end"] == "10:30"

    # replace keeps a done block and refuses an overlap with it
    call("update_block", block_id=only["block_id"], status="done")
    with pytest.raises(ToolError, match="Renamed"):
        call("set_day_plan", date=FAR, blocks=[_block("09:15", "09:45", "Clash")])
    kept = call(
        "set_day_plan", date=FAR, blocks=[_block("11:00", "12:00", "After", learning_track=PROB)]
    )
    assert [(b["title"], b["status"]) for b in kept["blocks"]] == [
        ("Renamed", "done"),
        ("After", "planned"),
    ]

    after = kept["blocks"][1]
    moved = call("move_block", block_id=after["block_id"], to_date="2026-12-02")
    assert moved["original"]["status"] == "moved" and moved["moved_to"]["start"] == "11:00"
    target = call("get_day_plan", date="2026-12-02")
    assert target["source"] == "carryover" and [b["title"] for b in target["blocks"]] == ["After"]

    call(
        "set_day_plan",
        date="2026-12-03",
        blocks=[
            _block("09:00", "10:00", "Work", learning_track=CODE),
            _block("10:00", "10:30", "break", kind="break"),
        ],
    )
    carried = call("carry_over", from_date="2026-12-03", to_date="2026-12-04")
    assert [m["original"]["title"] for m in carried["moved"]] == ["Work"]  # the break stays
    assert carried["unmoved"] == []
    assert [b["kind"] for b in call("get_day_plan", date="2026-12-03")["blocks"]] == [
        "study",
        "break",
    ]


def test_start_session_links_block_and_suggests(tools: TestClient) -> None:
    today = tools.get("/api/health").json()["day_key"]
    # 04:00–03:59 covers the whole logical day (ends before the rollover), so it is "current" now.
    plan = call(
        "set_day_plan",
        date=today,
        blocks=[_block("04:00", "03:59", "All day", learning_track=PROB, attempt_ids=[])],
    )
    block = plan["blocks"][0]
    assert plan["current_block"]["block_id"] == block["block_id"]

    free = call("start_session", mode="learn", goal="no block")
    assert free["block_id"] is None
    assert free["suggested_block"]["block_id"] == block["block_id"]
    assert call("get_day_plan", date=today)["blocks"][0]["status"] == "planned"  # not linked
    call("end_session", gains="g", habits_observed="h", next_session_plan=[])

    with pytest.raises(ToolError, match="404"):
        call("start_session", mode="learn", goal="x", block_id=99999)
    linked = call("start_session", mode="learn", goal="on block", block_id=block["block_id"])
    assert linked["block_id"] == block["block_id"] and "suggested_block" not in linked
    view = call("get_day_plan", date=today)
    assert view["blocks"][0]["status"] == "active" and view["blocks"][0]["actual_start"]
    assert view["blocks"][0]["tutor_sessions"][0]["tutor_session_id"] == linked["tutor_session_id"]
    call("log_attempt", **ATTEMPT)
    ended = call(
        "end_session", gains="g", habits_observed="h", next_session_plan=[], block_status="partial"
    )
    assert ended["block_id"] == block["block_id"]
    after = call("get_day_plan", date=today)["blocks"][0]
    assert after["status"] == "partial" and after["actual_end"]
    # a partial block can be resumed; a done one cannot
    again = call("start_session", mode="learn", goal="again", block_id=block["block_id"])
    assert call("get_day_plan", date=today)["blocks"][0]["status"] == "active"
    call("end_session", gains="g", habits_observed="h", next_session_plan=[])
    assert call("get_day_plan", date=today)["blocks"][0]["status"] == "done"
    assert again["tutor_session_id"] != linked["tutor_session_id"]
    with pytest.raises(ToolError, match="is done"):
        call("start_session", mode="learn", goal="again", block_id=block["block_id"])


def test_delete_session_tool(tools: TestClient) -> None:
    empty = call("start_session", mode="review", goal="Planning only")
    call("end_session", gains="", habits_observed="", next_session_plan=["09:00 plan"])
    assert call("delete_session", tutor_session_id=empty["tutor_session_id"]) == {
        "deleted": True,
        "tutor_session_id": empty["tutor_session_id"],
    }
    with pytest.raises(ToolError, match="404"):
        call("delete_session", tutor_session_id=empty["tutor_session_id"])

    full = call("start_session", mode="drill_prob", goal="g")
    call("log_attempt", **ATTEMPT)
    call("end_session", gains="g", habits_observed="h", next_session_plan=[])
    with pytest.raises(ToolError, match="cannot be deleted"):
        call("delete_session", tutor_session_id=full["tutor_session_id"])


def test_tool_count_and_docstrings() -> None:
    tools_ = {t.name: t for t in asyncio.run(mcp_server.server.list_tools())}
    assert len(tools_) == 31
    assert "Do NOT create a tutoring session to store a plan" in (
        tools_["set_day_plan"].description or ""
    )
    assert "set_day_plan" in (tools_["end_session"].description or "")
    props = tools_["set_day_plan"].input_schema["properties"]
    assert props["blocks"]["items"]["$ref"].endswith("PlanBlock")


def test_update_block_response_matches_get_day_plan(tools: TestClient) -> None:
    """Bug: update_block saved the links but answered with `topics: []`, `items: []`."""
    plan = call(
        "set_day_plan",
        date=FAR,
        blocks=[_block("19:30", "20:00", "ML evening recall", kind="review", learning_track=ML)],
    )
    block_id = plan["blocks"][0]["block_id"]
    call("start_session", mode="drill_prob", goal="g")
    attempt = call("log_attempt", **{**ATTEMPT, "result": "wrong"})["attempt_id"]
    call("end_session", gains="g", habits_observed="h", next_session_plan=[])
    out = call(
        "update_block",
        block_id=block_id,
        attempt_ids=[attempt],
        topic_slugs=["training-loop", "bayes"],
    )
    assert [t["slug"] for t in out["topics"]] == ["training-loop", "bayes"]
    assert [i["attempt_id"] for i in out["items"]] == [attempt]
    listed = next(b for b in call("get_day_plan", date=FAR)["blocks"] if b["block_id"] == block_id)
    assert out == listed


def test_set_day_plan_topic_track_messages_and_kind_first_tracks(tools: TestClient) -> None:
    with pytest.raises(
        ToolError,
        match=r"topic\(s\) bayes \(track probability-quant\) don't match block track "
        r"leetcode-neetcode-150",
    ):
        call(
            "set_day_plan",
            date=FAR,
            blocks=[_block("09:00", "10:00", "X", learning_track=CODE, topic_slugs=["bayes"])],
        )
    with pytest.raises(ToolError, match=r"unknown topic slug\(s\): nope"):
        call(
            "set_day_plan",
            date=FAR,
            blocks=[_block("09:00", "10:00", "X", learning_track=CODE, topic_slugs=["nope"])],
        )
    plan = call(
        "set_day_plan",
        date=FAR,
        blocks=[
            _block("09:00", "10:00", "Recall", kind="review", learning_track=ML,
                   topic_slugs=["bayes", "training-loop"]),
            _block("10:00", "11:00", "WiFi DSP project", kind="project", learning_track=CODE),
            _block("11:00", "11:30", "Buffer", kind="admin", learning_track=CODE),
            _block("11:30", "12:00", "Log & wrap", kind="admin"),
            _block("12:00", "12:30", "Named", kind="project", track_key="wifi_scanner"),
        ],
    )  # fmt: skip
    assert [(b["kind"], b["track_key"]) for b in plan["blocks"]] == [
        ("review", "ml_pipelines"),  # mixed tracks allowed on review; key from learning_track
        ("project", "projects"),
        ("admin", None),
        ("admin", None),
        ("project", "wifi_scanner"),
    ]
    assert [t["track"] for t in plan["blocks"][0]["topics"]] == [PROB, ML]
