"""FocusOS MCP server for an external Claude tutor (stdio transport).

Exposes the tutor module (and interview deadlines via applications) as MCP tools. It is a thin
client of the running FocusOS API (`FOCUSOS_API_URL`, default http://127.0.0.1:8321/api) so the
app stays the single writer of `data/focusos.db`; nothing here touches the database directly.

Run: `uv run python -m backend.mcp_server` (Claude Desktop launches it; see
docs/TUTOR_INTEGRATION.md).
stdout is the protocol channel: log to stderr only.
"""

from __future__ import annotations

import logging
import os
import sys
from datetime import date
from typing import Any, Literal

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

API_URL = os.environ.get("FOCUSOS_API_URL", "http://127.0.0.1:8321/api").rstrip("/")
TIMEOUT = float(os.environ.get("FOCUSOS_MCP_TIMEOUT", "15"))

logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="focusos-mcp %(message)s")
log = logging.getLogger("focusos-mcp")

Area = Literal["Prob", "Stats", "Fin", "Code"]
Result = Literal["correct", "right_idea_flawed", "wrong", "correct_too_slow"]
Mode = Literal[
    "drill_prob", "drill_code", "drill_mix", "learn", "mock", "review", "explain", "diagnostic"
]
ErrorTag = Literal[
    "SETUP",
    "CONDITIONING",
    "OVERCOUNT",
    "ALGEBRA",
    "APPROX",
    "PATTERN-MISS",
    "DP-STATE",
    "EDGE",
    "COMPLEXITY",
    "SPEED",
    "COMMS",
]
INTERVIEW_STAGES = ("online_test", "interview", "final")

server = MCPServer(
    "focusos",
    instructions=(
        "FocusOS is Tony's local progress tracker. Use start_session before log_attempt, log every "
        "question attempted, and end_session when done. Only one tutor session is open at a time, "
        "so log_attempt and end_session default to it; pass tutor_session_id only to target a "
        "specific session. Read get_due_items and get_mastery at the start of a session. "
        "get_stats is Tony's attribute radar (0-100 per attribute, with the basis); "
        "save_stats_snapshot at the end of a study day records it for history. All dates are "
        "YYYY-MM-DD in Europe/London; a day rolls over at 04:00."
    ),
)


class FocusOSError(ToolError):
    """A clear, tutor-readable error (invalid input, state conflict, app not running).
    Subclassing ToolError makes the SDK return the message to the client instead of hiding it."""


def _http() -> httpx.Client:
    """A fresh client per call (the server is stateless); tests swap this for a TestClient."""
    return httpx.Client(base_url=f"{API_URL}/", timeout=TIMEOUT)


def _call(method: str, path: str, *, json: Any = None, params: dict[str, Any] | None = None) -> Any:
    client = _http()
    try:
        resp = client.request(method, path.lstrip("/"), json=json, params=params)
    except httpx.ConnectError as exc:
        raise FocusOSError(
            f"FocusOS is not reachable at {API_URL}. Start it on the Mac with `make start` "
            "(or scripts/focusos.command) and try again."
        ) from exc
    finally:
        client.close()
    if resp.status_code >= 400:
        try:
            detail = resp.json().get("detail", resp.text)
        except ValueError:
            detail = resp.text
        raise FocusOSError(f"{method} {path} -> {resp.status_code}: {detail}")
    if resp.status_code == 204:
        return None
    return resp.json()


def _today() -> str:
    return str(_call("GET", "/health")["day_key"])


def _day(value: str | None, name: str) -> str | None:
    if value is None or value == "":
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise FocusOSError(f"{name} must be YYYY-MM-DD, got {value!r}") from exc


# --- sessions ---------------------------------------------------------------------------


@server.tool()
def start_session(mode: Mode, goal: str) -> dict[str, Any]:
    """Open a tutoring session. Fails (409) while another session is still open: end it first.
    Returns tutor_session_id; log_attempt and end_session use the open session by default, so you
    only need to pass it back to target a specific session."""
    row = _call("POST", "/tutor/sessions", json={"mode": mode, "goal": goal})
    return {
        "tutor_session_id": row["id"],
        "mode": row["mode"],
        "goal": row["goal"],
        "started_at": row["started_at"],
    }


@server.tool()
def log_attempt(
    area: Area,
    topic: str,
    item: str,
    result: Result,
    hint_rung: int,
    target_seconds: int,
    tutor_session_id: int | None = None,
    time_seconds: int | None = None,
    is_variant_of: int | None = None,
    error_tags: list[ErrorTag] | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    """Log one attempted question into the currently open tutor session (or into
    `tutor_session_id` if given). `topic` must be an existing topic name for the area (see
    list_topics / add_topic). `hint_rung` 0 = unaided … 4 = full solution given. `is_variant_of` is
    the attempt_id of the original problem when this is a variant. Returns attempt_id, the session
    it was logged into and the computed review date (`next_due`, `interval_days`). Fails with a
    clear message when no session is open: call start_session first."""
    if not 0 <= hint_rung <= 4:
        raise FocusOSError(
            "hint_rung must be an integer from 0 (unaided) to 4 (full solution given)"
        )
    body = {
        "session_id": tutor_session_id,
        "area": area,
        "topic": topic,
        "item": item,
        "result": result,
        "hint_rung": hint_rung,
        "target_seconds": target_seconds,
        "time_seconds": time_seconds,
        "is_variant_of": is_variant_of,
        "error_tags": error_tags or [],
        "notes": notes,
    }
    row = _call("POST", "/tutor/attempts", json=body)
    return {
        "attempt_id": row["id"],
        "tutor_session_id": row["session_id"],
        "next_due": row["next_due"],
        "interval_days": row["interval_days"],
        "topic": row["topic"],
        "area": row["area"],
        "question_id": row.get("question_id"),
    }


@server.tool()
def end_session(
    gains: str,
    habits_observed: str,
    next_session_plan: list[str],
    tutor_session_id: int | None = None,
) -> dict[str, Any]:
    """Close the currently open tutor session (or `tutor_session_id` if given) and store what was
    gained, habits observed and the plan for next time. Returns the session summary: score (0–1),
    avg hint rung, % of timed attempts on target, counts by result and by error tag, topics touched.
    Fails with a clear message when no session is open."""
    target = "current" if tutor_session_id is None else str(tutor_session_id)
    return _summary(
        _call(
            "POST",
            f"/tutor/sessions/{target}/end",
            json={
                "gains": gains,
                "habits_observed": habits_observed,
                "next_session_plan": next_session_plan,
            },
        )
    )


@server.tool()
def get_recent_sessions(n: int = 5) -> list[dict[str, Any]]:
    """The most recent tutoring sessions (newest first) with their summaries."""
    return [_summary(s) for s in _call("GET", "/tutor/sessions", params={"n": max(1, n)})]


def _summary(session: dict[str, Any]) -> dict[str, Any]:
    out = {
        "tutor_session_id": session["id"],
        "mode": session["mode"],
        "goal": session["goal"],
        "started_at": session["started_at"],
        "ended_at": session.get("ended_at"),
        "gains": session.get("gains"),
        "habits_observed": session.get("habits_observed"),
        "next_session_plan": session.get("next_session_plan") or [],
    }
    summary = session.get("summary") or {}
    out.update(summary)
    return out


# --- mastery & reviews ------------------------------------------------------------------


@server.tool()
def get_mastery() -> list[dict[str, Any]]:
    """Every active topic with its mastery level (0 Unseen, 1 Exposed, 2 Assisted, 3 Independent,
    4 Interview-ready), last_seen, next_due and notes."""
    return list(_call("GET", "/tutor/mastery"))


@server.tool()
def update_mastery(area: Area, topic: str, level: int, notes: str | None = None) -> dict[str, Any]:
    """Set a topic's mastery level (0–4) and optionally replace its notes."""
    if not 0 <= level <= 4:
        raise FocusOSError("level must be 0 (Unseen) … 4 (Interview-ready)")
    body: dict[str, Any] = {"area": area, "topic": topic, "level": level}
    if notes is not None:
        body["notes"] = notes
    return dict(_call("PUT", "/tutor/mastery", json=body))


@server.tool()
def get_due_items(as_of_date: str | None = None) -> list[dict[str, Any]]:
    """Attempts due for review on or before `as_of_date` (default today), oldest due first. Re-log
    a reviewed item with log_attempt (pass is_variant_of=attempt_id for a variant)."""
    params = {"as_of": _day(as_of_date, "as_of_date")} if as_of_date else {}
    return list(_call("GET", "/tutor/attempts/due", params=params))


@server.tool()
def get_error_tag_counts(
    since_date: str | None = None, last_n_sessions: int | None = None
) -> dict[str, Any]:
    """Counts per error tag, optionally since a date and/or over the last N sessions (both
    filters apply together)."""
    params: dict[str, Any] = {}
    if since_date:
        params["since"] = _day(since_date, "since_date")
    if last_n_sessions is not None:
        params["last_n_sessions"] = max(1, last_n_sessions)
    return dict(_call("GET", "/tutor/error-tags", params=params))


# --- topics ----------------------------------------------------------------------------


@server.tool()
def list_topics(area: Area | None = None) -> list[dict[str, Any]]:
    """The editable topic list (per area). Use the `name` values as `topic` in log_attempt."""
    params = {"area": area} if area else {}
    return list(_call("GET", "/tutor/topics", params=params))


@server.tool()
def add_topic(area: Area, topic: str) -> dict[str, Any]:
    """Add a topic to an area (409 if it already exists)."""
    return dict(_call("POST", "/tutor/topics", json={"area": area, "name": topic}))


# --- habit notes -----------------------------------------------------------------------


@server.tool()
def add_habit_note(text: str) -> dict[str, Any]:
    """Record a learned habit or preference about how Tony works (persisted across sessions)."""
    return dict(_call("POST", "/tutor/habit-notes", json={"text": text}))


@server.tool()
def get_habit_notes() -> list[dict[str, Any]]:
    """All habit/preference notes, oldest first."""
    return list(_call("GET", "/tutor/habit-notes"))


# --- interview deadlines (stored in the applications pipeline) --------------------------


@server.tool()
def add_deadline(firm: str, date: str, format: str) -> dict[str, Any]:
    """Record an upcoming interview: firm, date (YYYY-MM-DD) and format (e.g. "60-min probability
    phone screen"). Stored on Tony's application for that firm (created if missing)."""
    day = _day(date, "date")
    firm_clean = firm.strip()
    if not firm_clean:
        raise FocusOSError("firm is required")
    existing = [
        a
        for a in _call("GET", "/applications", params={"active_only": "true"})
        if str(a["company"]).strip().lower() == firm_clean.lower()
    ]
    note = f"[interview {day}] {format.strip()}" if format.strip() else f"[interview {day}]"
    if existing:
        app = existing[0]
        patch: dict[str, Any] = {
            "deadline": day,
            "notes": "\n".join(filter(None, [app.get("notes"), note])),
        }
        if app["stage"] not in (*INTERVIEW_STAGES, "offer"):
            patch["stage"] = "interview"
        row = _call("PATCH", f"/applications/{app['id']}", json=patch)
    else:
        row = _call(
            "POST",
            "/applications",
            json={
                "company": firm_clean,
                "role": format.strip() or "Interview",
                "stage": "interview",
                "deadline": day,
                "priority": 1,
                "notes": note,
            },
        )
    return _deadline_row(row, _today())


@server.tool()
def get_deadlines() -> list[dict[str, Any]]:
    """Upcoming interviews (applications at online-test / interview / final stage with a date),
    soonest first, with days_until."""
    today = _today()
    rows = _call("GET", "/applications/deadlines", params={"days": 365})
    out = [
        _deadline_row(r, today)
        for r in rows
        if r.get("deadline") and r["stage"] in INTERVIEW_STAGES and r["deadline"] >= today
    ]
    return sorted(out, key=lambda r: (r["date"], r["firm"]))


def _deadline_row(app: dict[str, Any], today: str) -> dict[str, Any]:
    day = app.get("deadline")
    days_until = (date.fromisoformat(day) - date.fromisoformat(today)).days if day else None
    return {
        "application_id": app["id"],
        "firm": app["company"],
        "role": app["role"],
        "date": day,
        "stage": app["stage"],
        "days_until": days_until,
        "format": app.get("notes"),
    }


# --- stats radar (profile module) ---------------------------------------------------------


def _axis(ax: dict[str, Any]) -> dict[str, Any]:
    return {
        "attribute_key": ax["attribute_key"],
        "name": ax["name"],
        "score": ax["score"],
        "confidence": ax["confidence"],
        "basis": ax["basis"],
    }


@server.tool()
def get_stats() -> dict[str, Any]:
    """Tony's current attribute radar: each attribute's score (0-100, null = no data yet), a
    confidence (0-1) and the basis it was computed from, plus the top-2 strengths and the 2 weakest
    attributes. Scores combine tutor mastery, practice accuracy and curriculum progress."""
    radar = _call("GET", "/profile/stats/current")
    by_key = {ax["attribute_key"]: ax for ax in radar["axes"]}

    def named(keys: list[str]) -> list[dict[str, Any]]:
        return [
            {"attribute_key": k, "name": by_key[k]["name"], "score": by_key[k]["score"]}
            for k in keys
            if k in by_key
        ]

    return {
        "computed_at": radar["computed_at"],
        "day_key": radar["day_key"],
        "attributes": [_axis(ax) for ax in radar["axes"]],
        "strengths": named(radar["strengths"]),
        "weaknesses": named(radar["weaknesses"]),
    }


@server.tool()
def save_stats_snapshot(label: str | None = None, note: str | None = None) -> dict[str, Any]:
    """Freeze the current stats radar as a dated snapshot (e.g. at the end of a study day) so each
    attribute's history can be compared later. `label` is a short title, `note` free text."""
    body: dict[str, Any] = {}
    if label and label.strip():
        body["label"] = label.strip()
    if note and note.strip():
        body["note"] = note.strip()
    snap = _call("POST", "/profile/stats/snapshots", json=body)
    return {
        "snapshot_id": snap["id"],
        "taken_at": snap["taken_at"],
        "day_key": snap["day_key"],
        "label": snap.get("label"),
        "trigger": snap["trigger"],
        "values": [
            {
                "attribute_key": v["attribute_key"],
                "name": v["attribute_name"],
                "score": v["score"],
                "confidence": v["confidence"],
            }
            for v in snap["values"]
        ],
    }


@server.tool()
def get_stats_history(attribute_key: str) -> dict[str, Any]:
    """How one attribute's score moved across saved snapshots (oldest first) plus its live value.
    Use the attribute_key values from get_stats."""
    key = attribute_key.strip()
    if not key:
        raise FocusOSError("attribute_key is required (see get_stats)")
    hist = _call("GET", "/profile/stats/history", params={"attribute_key": key})
    current = hist.get("current")
    return {
        "attribute_key": hist["attribute_key"],
        "name": hist["name"],
        "points": [
            {
                "day_key": p["day_key"],
                "taken_at": p["taken_at"],
                "label": p.get("label"),
                "trigger": p["trigger"],
                "score": p["score"],
                "confidence": p["confidence"],
            }
            for p in hist["points"]
        ],
        "current": _axis(current) if current else None,
    }


def main() -> None:
    log.info("starting (API %s)", API_URL)
    server.run("stdio")


if __name__ == "__main__":
    main()
