"""FocusOS MCP server for an external Claude tutor (stdio transport).

Exposes the tutor module (and interview deadlines via applications) as MCP tools. It is a thin
client of the running FocusOS API (`FOCUSOS_API_URL`, default http://127.0.0.1:8321/api) so the
app stays the single writer of `data/focusos.db`; nothing here touches the database directly.

Run: `uv run python -m backend.mcp_server` (Claude Desktop launches it; see
docs/TUTOR_INTEGRATION.md).
stdout is the protocol channel: log to stderr only.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from datetime import date, time
from typing import Any, Literal
from urllib.parse import quote

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field

API_URL = os.environ.get("FOCUSOS_API_URL", "http://127.0.0.1:8321/api").rstrip("/")
TIMEOUT = float(os.environ.get("FOCUSOS_MCP_TIMEOUT", "15"))

logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="focusos-mcp %(message)s")
log = logging.getLogger("focusos-mcp")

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
BlockKind = Literal[
    "study", "focus", "review", "break", "meal", "unavailable", "project", "admin", "stop"
]
BlockStatusUpdate = Literal["planned", "done", "partial", "skipped"]
BlockStatusOnEnd = Literal["done", "partial", "skipped"]
SUGGESTABLE_KINDS = ("focus", "review")

server = MCPServer(
    "focusos",
    instructions=(
        "FocusOS is Tony's local progress tracker. Use start_session before log_attempt, log every "
        "question attempted, and end_session when done. Only one tutor session is open at a time, "
        "so log_attempt and end_session default to it; pass tutor_session_id only to target a "
        "specific session. Read get_due_items and get_mastery at the start of a session. "
        "Topics live in learning tracks (list_tracks): progress, mastery, due items, error tags "
        "and day plans cover ACTIVE tracks and topics only; archived ones keep every attempt and "
        "level and come back with restore_track / restore_topic. add_track, update_track, "
        "add_topic and move_topic shape the curriculum; `track` arguments take a slug or a name. "
        "get_stats is Tony's attribute radar (0-100 per attribute, with the basis) plus per-track "
        "progress and the overall figure; save_stats_snapshot at the end of a study day records "
        "both for history. Day plans: "
        "set_day_plan writes a dated, time-blocked plan (one plan per date, idempotent) and "
        "get_day_plan reads it with due-item coverage; never open a tutor session just to store "
        "a plan. All dates are YYYY-MM-DD in Europe/London; a day rolls over at 04:00."
    ),
)


class FocusOSError(ToolError):
    """A clear, tutor-readable error (invalid input, state conflict, app not running).
    Subclassing ToolError makes the SDK return the message to the client instead of hiding it.
    `status` / `detail` carry the API response when there was one."""

    def __init__(self, message: str, status: int | None = None, detail: Any = None) -> None:
        super().__init__(message)
        self.status = status
        self.detail = detail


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
        shown = detail.get("message", detail) if isinstance(detail, dict) else detail
        raise FocusOSError(
            f"{method} {path} -> {resp.status_code}: {shown}", resp.status_code, detail
        )
    if resp.status_code == 204:
        return None
    return resp.json()


def _today() -> str:
    return str(_call("GET", "/health")["day_key"])


def _ref(value: str, name: str) -> str:
    """A track/topic reference as a URL path segment (names may hold "/", "&", spaces)."""
    text = value.strip()
    if not text:
        raise FocusOSError(f"{name} is required")
    return quote(text, safe="")


def _day(value: str | None, name: str) -> str | None:
    if value is None or value == "":
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise FocusOSError(f"{name} must be YYYY-MM-DD, got {value!r}") from exc


def _hhmm(value: str | None, name: str) -> str | None:
    """Local wall-clock time as HH:MM (24 h)."""
    if value is None or value == "":
        return None
    text = value.strip()
    try:
        parsed = time.fromisoformat(text)
    except ValueError as exc:
        raise FocusOSError(f"{name} must be HH:MM (24-hour, Europe/London), got {value!r}") from exc
    return parsed.strftime("%H:%M")


# --- sessions ---------------------------------------------------------------------------


@server.tool()
def start_session(mode: Mode, goal: str, block_id: int | None = None) -> dict[str, Any]:
    """Open a tutoring session (for actually tutoring: questions, drills, learning). Fails (409)
    while another session is still open: end it first. Returns tutor_session_id; log_attempt and
    end_session use the open session by default, so you only need to pass it back to target a
    specific session. Pass `block_id` (from get_day_plan) to work on a planned block: the block
    becomes in-progress and the session is linked to it. Without `block_id`, a `suggested_block`
    is returned when a study/review block of today's plan covers the current time — it is NOT
    linked automatically; call start_session again with that block_id if it is the right one.
    Do NOT open a session to store a day plan: use set_day_plan."""
    suggested: dict[str, Any] | None = None
    if block_id is not None:
        block = _call("GET", f"/planner/blocks/{block_id}")  # 404 → clear error before starting
        if block["status"] in ("done", "skipped", "moved"):
            raise FocusOSError(
                f"block {block_id} ({block['action']}) is {block['status']}; pick a planned "
                "block from get_day_plan or omit block_id"
            )
    else:
        suggested = _suggested_block()
    row = _call(
        "POST",
        "/tutor/sessions",
        json={"mode": mode, "goal": goal, "plan_block_id": block_id},
    )
    out = {
        "tutor_session_id": row["id"],
        "mode": row["mode"],
        "goal": row["goal"],
        "started_at": row["started_at"],
        "block_id": row.get("plan_block_id"),
    }
    if block_id is None:
        out["suggested_block"] = suggested
    return out


def _suggested_block() -> dict[str, Any] | None:
    """Today's study/review block covering now, if it is still planned or in progress."""
    view = _call("GET", "/planner/day")
    current = view.get("current_block_id")
    if current is None:
        return None
    for block in view.get("blocks", []):
        if (
            block["id"] == current
            and block["kind"] in SUGGESTABLE_KINDS
            and block["status"] in ("planned", "active")
        ):
            return _block_summary(block)
    return None


@server.tool()
def log_attempt(
    topic: str,
    item: str,
    result: Result,
    hint_rung: int,
    target_seconds: int,
    tutor_session_id: int | None = None,
    track: str | None = None,
    time_seconds: int | None = None,
    is_variant_of: int | None = None,
    error_tags: list[ErrorTag] | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    """Log one attempted question into the currently open tutor session (or into
    `tutor_session_id` if given). `topic` is an existing topic name or slug (see list_topics /
    add_topic); pass `track` (slug or name) or write `track:topic` when the same topic name
    exists in two tracks. An archived topic or track is refused with the restore call to make.
    `hint_rung` 0 = unaided … 4 = full solution given. `is_variant_of` is the attempt_id of the
    original problem when this is a variant. Returns attempt_id, the session it was logged into
    and the computed review date (`next_due`, `interval_days`). Fails with a clear message when
    no session is open: call start_session first."""
    if not 0 <= hint_rung <= 4:
        raise FocusOSError(
            "hint_rung must be an integer from 0 (unaided) to 4 (full solution given)"
        )
    body = {
        "session_id": tutor_session_id,
        "track": track,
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
        "track": row["track"],
        "question_id": row.get("question_id"),
    }


@server.tool()
def end_session(
    gains: str,
    habits_observed: str,
    next_session_plan: list[str],
    tutor_session_id: int | None = None,
    block_status: BlockStatusOnEnd | None = None,
) -> dict[str, Any]:
    """Close the currently open tutor session (or `tutor_session_id` if given) and store what was
    gained and the habits observed. `next_session_plan` is for *tutoring notes for the next
    session* (what to drill, what to re-test) — NOT for a day schedule: write those with
    set_day_plan. If the session was started with a block_id, the linked block is closed as
    `block_status` (default done; partial / skipped when the block was not really completed) with
    its actual end time. Returns the session summary: score (0–1), avg hint rung, % of timed
    attempts on target, counts by result and by error tag, topics touched. Fails with a clear
    message when no session is open."""
    target = "current" if tutor_session_id is None else str(tutor_session_id)
    body: dict[str, Any] = {
        "gains": gains,
        "habits_observed": habits_observed,
        "next_session_plan": next_session_plan,
    }
    if block_status is not None:
        body["block_status"] = block_status
    return _summary(_call("POST", f"/tutor/sessions/{target}/end", json=body))


@server.tool()
def delete_session(tutor_session_id: int) -> dict[str, Any]:
    """Delete a tutor session that has **no attempts** (an empty "planning only" session created
    by mistake). Refused (409) when the session has attempts: those are evidence."""
    _call("DELETE", f"/tutor/sessions/{tutor_session_id}")
    return {"deleted": True, "tutor_session_id": tutor_session_id}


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
        "block_id": session.get("plan_block_id"),
    }
    summary = session.get("summary") or {}
    out.update(summary)
    return out


# --- mastery & reviews ------------------------------------------------------------------


@server.tool()
def get_mastery(include_archived: bool = False) -> list[dict[str, Any]]:
    """Every topic of the ACTIVE tracks with its track, mastery level (0 Unseen, 1 Exposed,
    2 Assisted, 3 Independent, 4 Interview-ready), last_seen, next_due, notes and attempt count.
    `include_archived=true` adds archived tracks' and topics' rows (flagged `archived`)."""
    return list(_call("GET", "/tutor/mastery", params={"include_archived": include_archived}))


@server.tool()
def update_mastery(
    topic: str, level: int, notes: str | None = None, track: str | None = None
) -> dict[str, Any]:
    """Set a topic's mastery level (0–4) and optionally replace its notes. `track` (slug or name)
    disambiguates a topic name that exists in several tracks."""
    if not 0 <= level <= 4:
        raise FocusOSError("level must be 0 (Unseen) … 4 (Interview-ready)")
    body: dict[str, Any] = {"topic": topic, "level": level}
    if track is not None:
        body["track"] = track
    if notes is not None:
        body["notes"] = notes
    return dict(_call("PUT", "/tutor/mastery", json=body))


@server.tool()
def get_due_items(
    as_of_date: str | None = None, include_archived: bool = False
) -> list[dict[str, Any]]:
    """Attempts due for review on or before `as_of_date` (default today), oldest due first, on
    ACTIVE tracks and topics only (`include_archived=true` lists the parked ones too). Re-log a
    reviewed item with log_attempt (pass is_variant_of=attempt_id for a variant)."""
    params: dict[str, Any] = {"include_archived": include_archived}
    if as_of_date:
        params["as_of"] = _day(as_of_date, "as_of_date")
    return list(_call("GET", "/tutor/attempts/due", params=params))


@server.tool()
def get_error_tag_counts(
    since_date: str | None = None,
    last_n_sessions: int | None = None,
    include_archived: bool = False,
) -> dict[str, Any]:
    """Counts per error tag over attempts on ACTIVE tracks and topics (`include_archived=true`
    for all), optionally since a date and/or over the last N sessions (both filters apply
    together)."""
    params: dict[str, Any] = {"include_archived": include_archived}
    if since_date:
        params["since"] = _day(since_date, "since_date")
    if last_n_sessions is not None:
        params["last_n_sessions"] = max(1, last_n_sessions)
    return dict(_call("GET", "/tutor/error-tags", params=params))


# --- learning tracks ---------------------------------------------------------------------


def _track_out(t: dict[str, Any]) -> dict[str, Any]:
    return {
        "slug": t["slug"],
        "name": t["name"],
        "status": t["status"],
        "description": t.get("description"),
        "weight": t["weight"],
        "target_level": t["target_level"],
        "sort_order": t["sort_order"],
        "plan_track_key": t.get("plan_track_key"),
        "topics_active": t["topics_active"],
        "topics_archived": t["topics_archived"],
        "archived_at": t.get("archived_at"),
    }


@server.tool()
def list_tracks(include_archived: bool = False) -> list[dict[str, Any]]:
    """The learning tracks (groups of topics) in sort order: slug (use it as `track`
    elsewhere), name, status (active / archived), weight (its share of the overall progress),
    target_level (the mastery level that counts as 100 % for a topic), plan_track_key (the
    FocusOS priority track day plans and the practice mirror file its time under) and topic
    counts. Archived tracks appear only with `include_archived=true`."""
    rows = _call("GET", "/tutor/tracks", params={"include_archived": include_archived})
    return [_track_out(t) for t in rows]


@server.tool()
def add_track(
    name: str,
    description: str | None = None,
    weight: float = 1.0,
    target_level: int = 4,
    plan_track_key: str | None = None,
) -> dict[str, Any]:
    """Create a learning track (its slug is derived from the name; 409 if one exists). Then
    add_topic to fill it. `plan_track_key` names the FocusOS priority track (probability,
    leetcode, ml_pipelines, agentic_ai, fpga, …) its study blocks are filed under; without one,
    day-plan blocks on this track need an explicit track_key."""
    body: dict[str, Any] = {"name": name, "weight": weight, "target_level": target_level}
    if description is not None:
        body["description"] = description
    if plan_track_key is not None:
        body["plan_track_key"] = plan_track_key
    return _track_out(_call("POST", "/tutor/tracks", json=body))


@server.tool()
def update_track(
    track: str,
    name: str | None = None,
    description: str | None = None,
    weight: float | None = None,
    target_level: int | None = None,
    sort_order: int | None = None,
    plan_track_key: str | None = None,
) -> dict[str, Any]:
    """Change a learning track's editable fields (only the ones passed; the slug never changes).
    `track` is the slug or name from list_tracks. Pass "" for `description` or `plan_track_key`
    to clear it. A name that another track already uses (as name or slug) is refused."""
    body: dict[str, Any] = {}
    for key, value in (
        ("name", name),
        ("description", description),
        ("weight", weight),
        ("target_level", target_level),
        ("sort_order", sort_order),
        ("plan_track_key", plan_track_key),
    ):
        if value is None:
            continue
        body[key] = None if key in ("description", "plan_track_key") and value == "" else value
    if not body:
        raise FocusOSError("nothing to update: pass at least one field")
    return _track_out(_call("PATCH", f"/tutor/tracks/{_ref(track, 'track')}", json=body))


@server.tool()
def archive_track(track: str) -> dict[str, Any]:
    """Stop focusing on a learning track: it leaves progress, mastery, due items, error tags and
    day plans, keeps every attempt and level, and restore_track brings it back as it was."""
    return _track_out(_call("POST", f"/tutor/tracks/{_ref(track, 'track')}/archive"))


@server.tool()
def restore_track(track: str) -> dict[str, Any]:
    """Make an archived learning track active again (its levels and reviews were kept)."""
    return _track_out(_call("POST", f"/tutor/tracks/{_ref(track, 'track')}/restore"))


# --- topics ----------------------------------------------------------------------------


def _topic_out(t: dict[str, Any]) -> dict[str, Any]:
    return {
        "topic_id": t["id"],
        "track": t["track"],
        "name": t["name"],
        "slug": t["slug"],
        "archived": t["archived"],
        "sort_order": t["sort_order"],
    }


@server.tool()
def list_topics(track: str | None = None, include_archived: bool = False) -> list[dict[str, Any]]:
    """The editable topic list (per track with `track` = slug or name). Use the `name` or `slug`
    values as `topic` in log_attempt. Archived topics and tracks appear only with
    `include_archived=true`."""
    params: dict[str, Any] = {"include_archived": include_archived}
    if track:
        params["track"] = track
    return [_topic_out(t) for t in _call("GET", "/tutor/topics", params=params)]


@server.tool()
def add_topic(track: str, topic: str) -> dict[str, Any]:
    """Add a topic to a learning track (`track` = slug or name from list_tracks; unknown tracks
    are refused naming the active ones; 409 if the topic already exists there)."""
    return _topic_out(_call("POST", "/tutor/topics", json={"track": track, "name": topic}))


@server.tool()
def move_topic(topic: str, new_track: str) -> dict[str, Any]:
    """Move a topic (with its mastery and attempts) to another learning track. `topic` is a name,
    slug or `track:slug`; `new_track` a slug or name."""
    return _topic_out(
        _call("POST", f"/tutor/topics/{_ref(topic, 'topic')}/move", json={"track": new_track})
    )


@server.tool()
def archive_topic(topic: str) -> dict[str, Any]:
    """Archive one topic: it leaves progress, due items and plans but keeps its level and
    attempts; log_attempt on it is refused until restore_topic."""
    return _topic_out(_call("POST", f"/tutor/topics/{_ref(topic, 'topic')}/archive"))


@server.tool()
def restore_topic(topic: str) -> dict[str, Any]:
    """Make an archived topic active again. Refused while its track is archived (restore_track
    first)."""
    return _topic_out(_call("POST", f"/tutor/topics/{_ref(topic, 'topic')}/restore"))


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


def _track_progress(t: dict[str, Any]) -> dict[str, Any]:
    return {
        "track": t["slug"],
        "name": t["name"],
        "status": t["status"],
        "progress": t["progress"],
        "mean_level": t["mean_level"],
        "topics": t["topics"],
        "topics_seen": t["topics_seen"],
        "attempts": t["attempts"],
        "weight": t["weight"],
        "target_level": t["target_level"],
    }


@server.tool()
def get_stats(include_archived: bool = False) -> dict[str, Any]:
    """Tony's progress: `overall_progress` (0-100, the weight-weighted mean of the ACTIVE
    learning tracks) and `tracks` (per-track progress = mean over its active topics of
    level/target_level, capped; archived tracks only with `include_archived=true`, never in the
    overall figure), plus the attribute radar: each attribute's score (0-100, null = no data
    yet), a confidence (0-1) and the basis it was computed from, and the top-2 strengths / 2
    weakest attributes. Radar scores combine tutor mastery on active tracks, practice accuracy
    and curriculum progress."""
    radar = _call("GET", "/profile/stats/current")
    progress = _call("GET", "/tutor/progress", params={"include_archived": include_archived})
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
        "overall_progress": progress["overall"],
        "tracks": [_track_progress(t) for t in progress["tracks"]],
        "attributes": [_axis(ax) for ax in radar["axes"]],
        "strengths": named(radar["strengths"]),
        "weaknesses": named(radar["weaknesses"]),
    }


@server.tool()
def save_stats_snapshot(label: str | None = None, note: str | None = None) -> dict[str, Any]:
    """Freeze the current stats radar and the per-track progress of the ACTIVE learning tracks
    as a dated snapshot (e.g. at the end of a study day) so each attribute's and track's history
    can be compared later. `label` is a short title, `note` free text."""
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
        "overall_progress": snap.get("overall_progress"),
        "tracks": [
            {
                "track": t["track_slug"],
                "name": t["track_name"],
                "progress": t["progress"],
                "mean_level": t["mean_level"],
                "topics": t["topics"],
                "topics_seen": t["topics_seen"],
            }
            for t in snap.get("tracks", [])
        ],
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
def get_stats_history(attribute_key: str | None = None, track: str | None = None) -> dict[str, Any]:
    """How one attribute's score (`attribute_key` from get_stats) or one learning track's
    progress (`track` slug from list_tracks) moved across saved snapshots, oldest first, plus the
    live value. Snapshots taken before 2026-11-25 carry no per-track figures."""
    key = (attribute_key or "").strip()
    slug = (track or "").strip()
    if bool(key) == bool(slug):
        raise FocusOSError("pass exactly one of attribute_key (see get_stats) or track")
    if slug:
        hist = _call("GET", "/profile/stats/track-history", params={"track": slug})
        current = hist.get("current")
        return {
            "track": hist["track_slug"],
            "name": hist["name"],
            "points": [
                {
                    "day_key": p["day_key"],
                    "taken_at": p["taken_at"],
                    "label": p.get("label"),
                    "trigger": p["trigger"],
                    "progress": p["progress"],
                    "mean_level": p["mean_level"],
                    "topics": p["topics"],
                    "topics_seen": p["topics_seen"],
                }
                for p in hist["points"]
            ],
            "current": _track_progress(current) if current else None,
        }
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


# --- day plans (planner module) -----------------------------------------------------------


class PlanBlock(BaseModel):
    """One time block of a day plan, as a chat writes it."""

    start: str = Field(description="HH:MM local (Europe/London)")
    end: str = Field(description="HH:MM local, after start")
    title: str = Field(min_length=1, max_length=300, description='short, e.g. "ML cold rebuild"')
    kind: BlockKind = Field(
        default="study",
        description="study (deep work on a topic), review (due items), project, admin, break, "
        "meal, unavailable, stop",
    )
    learning_track: str | None = Field(
        default=None,
        description="learning track (slug or name from list_tracks) the block works on; omitted, "
        "the first topic's track. Picks the default track_key through its plan_track_key",
    )
    mode: Mode | None = Field(default=None, description="the start_session mode to use for it")
    notes: str | None = Field(
        default=None,
        max_length=4000,
        description="the detailed instructions: targets, checks, what to say aloud",
    )
    optional: bool = Field(default=False, description="cut first if the day overruns")
    priority: int = Field(default=2, ge=1, le=3, description="1 = must do, 3 = nice to have")
    topic_slugs: list[str] = Field(
        default_factory=list, description="tutor topic slugs from get_mastery / list_topics"
    )
    attempt_ids: list[int] = Field(
        default_factory=list, description="due review items (attempt_id from get_due_items)"
    )
    track_key: str | None = Field(
        default=None,
        description="FocusOS priority track key (probability, leetcode, ml_pipelines, "
        "wifi_scanner, dsp_projects, fpga, projects, applications, …). Omitted, it is derived "
        "kind first: project → `projects` (name wifi_scanner / dsp_projects / fpga here to file "
        "the time on that project instead); admin → no track (Buffer, Log & wrap are not study "
        "time); study/review from the learning track's plan_track_key (`learning_track`, else "
        "the first topic's track). A study/review block with neither learning track, topics "
        "nor track_key is rejected",
    )


def _block_summary(block: dict[str, Any]) -> dict[str, Any]:
    kind = block["kind"]
    return {
        "block_id": block["id"],
        "start": block["start_time"][:5],
        "end": block["end_time"][:5],
        "title": block["action"],
        "kind": "study" if kind == "focus" else kind,
        "learning_track": block.get("learning_track"),
        "mode": block.get("mode"),
        "status": block["status"],
        "optional": block.get("optional", False),
        "priority": block.get("priority", 2),
        "track_key": block.get("track_key"),
        "planned_minutes": block["planned_minutes"],
    }


def _block_full(block: dict[str, Any]) -> dict[str, Any]:
    out = _block_summary(block)
    out.update(
        {
            "notes": block.get("notes"),
            "status_note": block.get("status_note"),
            "actual_start": block.get("actual_start"),
            "actual_end": block.get("actual_end"),
            "actual_minutes": block.get("actual_minutes"),
            "moved_to_block_id": block.get("moved_to_block_id"),
            "topics": [
                {
                    "slug": t["slug"],
                    "name": t["name"],
                    "track": t["track"],
                    "level": t["level"],
                    "archived": t.get("archived", False),
                }
                for t in block.get("topics", [])
            ],
            "items": [
                {
                    "attempt_id": i["attempt_id"],
                    "track": i["track"],
                    "topic": i["topic"],
                    "item": i["item"],
                    "next_due": i["next_due"],
                    "due": i["due"],
                    "covered": i["covered"],
                }
                for i in block.get("items", [])
            ],
            "tutor_sessions": [
                {
                    "tutor_session_id": x["tutor_session_id"],
                    "mode": x["mode"],
                    "goal": x["goal"],
                    "started_at": x["started_at"],
                    "ended_at": x["ended_at"],
                    "attempts": x["attempts"],
                }
                for x in block.get("tutor_sessions", [])
            ],
            "after_hard_stop": block.get("after_hard_stop", False),
            "outside_window": block.get("outside_window", False),
        }
    )
    return out


def _hms(value: Any) -> str | None:
    return value[:5] if isinstance(value, str) else None


def _plan_view(view: dict[str, Any]) -> dict[str, Any]:
    blocks = view.get("blocks", [])
    current = view.get("current_block_id")
    hms = _hms
    return {
        "date": view["day_key"],
        "exists": view["exists"],
        "is_today": view["is_today"],
        "revision": view.get("revision"),
        "status": view.get("status"),
        "source": view.get("source"),
        "summary": view.get("summary"),
        "work_window_start": hms(view.get("work_window_start")),
        "hard_stop": hms(view.get("hard_stop")),
        "deferred_notes": view.get("deferred_notes"),
        "window": {
            "start": hms(view["window"]["start"]),
            "end": hms(view["window"]["end"]),
            "from_plan": view["window"]["from_plan"],
        },
        "current_block": next((_block_summary(b) for b in blocks if b["id"] == current), None),
        "blocks": [_block_full(b) for b in blocks],
        "coverage": view["coverage"],
        "totals": view["totals"],
        "warnings": view.get("warnings", []),
    }


def _block_payload(b: PlanBlock | dict[str, Any]) -> dict[str, Any]:
    block = b if isinstance(b, PlanBlock) else PlanBlock.model_validate(b)
    kind = "focus" if block.kind == "study" else block.kind
    return {
        "start_time": _hhmm(block.start, "start"),
        "end_time": _hhmm(block.end, "end"),
        "action": block.title.strip(),
        "kind": kind,
        "learning_track": block.learning_track,
        "mode": block.mode,
        "notes": block.notes,
        "optional": block.optional,
        "priority": block.priority,
        "topic_slugs": list(block.topic_slugs),
        "attempt_ids": list(block.attempt_ids),
        "track_key": block.track_key,
    }


@server.tool()
def set_day_plan(
    date: str,
    blocks: list[PlanBlock],
    summary: str | None = None,
    work_window_start: str | None = None,
    hard_stop: str | None = None,
    deferred_notes: str | None = None,
    expected_revision: int | None = None,
) -> dict[str, Any]:
    """Use this to plan a day. Do NOT create a tutoring session to store a plan. Writes the plan
    for `date` (YYYY-MM-DD) in one idempotent call: there is one plan per date; calling it again
    replaces EVERY block that is still `planned` — including ones Tony edited in the app or that
    were carried over from another day (a dropped carried-over block goes back to its original
    day, with a warning) — and keeps blocks already in progress / done / partial / skipped /
    moved (a new block overlapping an in-progress or finished block is an error listing the
    conflicts). Read get_day_plan first and pass its `revision` as `expected_revision` so you
    never overwrite a plan another chat or Tony changed meanwhile. Each block: start, end
    (HH:MM), title, kind, optional notes/optional/priority/topic_slugs/attempt_ids/mode. Tracks
    (see PlanBlock): study/review blocks need a `learning_track`, topics or an explicit
    `track_key`; project blocks go on the `projects` track unless `track_key` names one; admin
    blocks get no track. Topics: a slug that exists in no track is rejected as unknown; an
    archived topic or track is rejected (restore it first); a topic from another learning track
    than the block's is rejected naming both tracks — except on `review` blocks, which may mix
    tracks (an evening recall across several; the track_key then follows `learning_track`, else
    the first topic's track). Rejected as a whole on: bad times, end <= start, overlapping
    blocks, unknown topic slug or attempt id, a topic from another track on a non-review block, a
    study/review block whose track cannot be derived, a date more than 60 days in the past.
    Accepted with `warnings` when a block lies outside
    work_window_start–hard_stop or an attempt is in two blocks. `summary`/`deferred_notes`:
    omitted = keep, "" = clear. Returns the full plan as get_day_plan does."""
    day = _day(date, "date")
    if not blocks:
        raise FocusOSError("blocks must not be empty (use update_block / move_block to edit)")
    body: dict[str, Any] = {
        "day_key": day,
        "blocks": [_block_payload(b) for b in blocks],
        "source": "chat",
        "expected_revision": expected_revision,
    }
    if summary is not None:
        body["summary"] = summary.strip() or None
    if work_window_start is not None:
        body["work_window_start"] = _hhmm(work_window_start, "work_window_start")
    if hard_stop is not None:
        body["hard_stop"] = _hhmm(hard_stop, "hard_stop")
    if deferred_notes is not None:
        body["deferred_notes"] = deferred_notes.strip() or None
    try:
        view = _call("PUT", "/planner/day", json=body)
    except FocusOSError as exc:
        detail = exc.detail if isinstance(exc.detail, dict) else {}
        if exc.status == 409 and detail.get("error") == "revision_mismatch":
            current = _plan_view(detail["plan"])
            raise FocusOSError(
                f"{detail.get('message')} Nothing was written. Re-read the plan and pass "
                f"expected_revision={detail.get('current_revision')} (or omit it). Current plan: "
                + json.dumps(current, ensure_ascii=False),
                exc.status,
                exc.detail,
            ) from exc
        raise
    return _plan_view(view)


@server.tool()
def get_day_plan(date: str | None = None) -> dict[str, Any]:
    """The day plan for `date` (default today, local) with every block's status, notes, linked
    topics (with mastery level), linked due items (`covered` once re-logged in a linked session)
    and tutor sessions; `current_block` (today only); `coverage` = due items as of that date vs
    the ones scheduled in blocks (`unscheduled` lists what is not planned anywhere; archived
    tracks' items are not due); `totals` = planned minutes by learning track / kind and done
    minutes. Without a plan it returns `exists: false` and
    the due items — never an error. Use the `revision` with set_day_plan and the block_ids with
    start_session / update_block / move_block."""
    params = {"day_key": _day(date, "date")} if date else None
    return _plan_view(_call("GET", "/planner/day", params=params))


@server.tool()
def update_block(
    block_id: int,
    status: BlockStatusUpdate | None = None,
    status_note: str | None = None,
    notes: str | None = None,
    start: str | None = None,
    end: str | None = None,
    title: str | None = None,
    optional: bool | None = None,
    priority: int | None = None,
    topic_slugs: list[str] | None = None,
    attempt_ids: list[int] | None = None,
    learning_track: str | None = None,
) -> dict[str, Any]:
    """Edit one block in place (only the fields you pass change). `status`: done / partial /
    skipped close it and fill its actual end time; `planned` undoes that. To put a block in
    progress use start_session(block_id=…), not this. Times are validated like set_day_plan
    (no overlap with the day's other live blocks). `attempt_ids` / `topic_slugs` replace the
    block's links (e.g. to schedule an unscheduled due item: pass the existing ids plus the new
    one); topics follow set_day_plan's track rule (they must be in the block's learning track,
    except on review blocks, which may mix tracks; archived topics are refused).
    `learning_track=""` clears the block's learning track (it then follows its first topic).
    Returns the block exactly as get_day_plan lists it, re-read after the update (topics with
    mastery, items, tutor sessions, window flags)."""
    body: dict[str, Any] = {}
    if learning_track is not None:
        body["learning_track"] = learning_track
    if status is not None:
        body["status"] = status
    if status_note is not None:
        body["status_note"] = status_note
    if notes is not None:
        body["notes"] = notes
    if start is not None:
        body["start_time"] = _hhmm(start, "start")
    if end is not None:
        body["end_time"] = _hhmm(end, "end")
    if title is not None:
        body["action"] = title.strip()
    if optional is not None:
        body["optional"] = optional
    if priority is not None:
        body["priority"] = priority
    if topic_slugs is not None:
        body["topic_slugs"] = topic_slugs
    if attempt_ids is not None:
        body["attempt_ids"] = attempt_ids
    if not body:
        raise FocusOSError("nothing to update: pass at least one field")
    block = _call("PATCH", f"/planner/blocks/{block_id}", json=body)
    return _block_full(block)


@server.tool()
def move_block(
    block_id: int, to_date: str, start: str | None = None, end: str | None = None
) -> dict[str, Any]:
    """Move a planned (or partially done) block to another day: a copy with its notes, topics and
    items is created on `to_date` (that day's plan is created if needed) and the original is
    marked `moved`. Without `start`/`end` the copy keeps its time if that slot is free, else takes
    the first free slot of the same length inside that day's work window; fails when nothing
    fits. Breaks, meals, unavailable and stop blocks are never moved."""
    body: dict[str, Any] = {"to_day_key": _day(to_date, "to_date")}
    if start is not None:
        body["start_time"] = _hhmm(start, "start")
    if end is not None:
        body["end_time"] = _hhmm(end, "end")
    res = _call("POST", f"/planner/blocks/{block_id}/move", json=body)
    return {
        "original": _block_summary(res["original"]),
        "moved_to": _block_summary(res["moved_to"]),
    }


@server.tool()
def carry_over(from_date: str, to_date: str) -> dict[str, Any]:
    """Carry every unfinished (planned or partial) study/review/project/admin block of
    `from_date` over to `to_date` with move_block semantics, e.g. at the end of a day that ran
    out. Returns what moved and what did not fit (with the reason). Breaks and meals stay."""
    res = _call(
        "POST",
        "/planner/day/carry-over",
        json={"from_day_key": _day(from_date, "from_date"), "to_day_key": _day(to_date, "to_date")},
    )
    return {
        "from_date": res["from_day_key"],
        "to_date": res["to_day_key"],
        "moved": [
            {"original": _block_summary(m["original"]), "moved_to": _block_summary(m["moved_to"])}
            for m in res["moved"]
        ],
        "unmoved": [
            {"block": _block_summary(u["block"]), "reason": u["reason"]} for u in res["unmoved"]
        ],
    }


def main() -> None:
    log.info("starting (API %s)", API_URL)
    server.run("stdio")


if __name__ == "__main__":
    main()
