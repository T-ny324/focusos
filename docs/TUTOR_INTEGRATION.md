# FocusOS ↔ Claude tutor integration

This document is written to be pasted to the tutor (a Claude chat used for quant-interview prep).
It describes the app the tutor logs into, the data it can read back, and the MCP tools it has.

## A. The app

### 1. Stack and how it runs
- **Backend**: Python 3.12, FastAPI, SQLAlchemy 2.0, Alembic migrations, Pydantic v2. Run with uv.
- **Frontend**: React 19 + TypeScript, Vite, Tailwind, TanStack Query (served by the backend as a built SPA).
- **How it runs**: one local process, `make start` (or double-click `scripts/focusos.command`), serving
  `http://127.0.0.1:8321`. Binds to loopback only; no cloud, no accounts, no telemetry. Migrations and the
  seed run automatically at startup; a database backup is taken at startup and every 24 h.
- **Modules** (each with its own tables, service and REST router): habits, sessions (focus timer),
  practice (question log + SM-2 reviews), tracks (curricula, projects), braingym, applications (job
  pipeline, interview deadlines), planner (day plan, draft generator), review (morning/shutdown rituals),
  profile (analytics, M3), agents (local LLM coach via Ollama), **tutor** (this integration).

### 2. Storage
- **SQLite**, one file: `data/focusos.db` under the repo root (WAL mode). Backups in
  `data/backups/`. Timestamps are stored in UTC and rendered in **Europe/London**; every row that
  belongs to a day carries a `day_key` (`YYYY-MM-DD`) computed with a **04:00 rollover** (work done at
  01:00 counts for the previous day).
- **Tables relevant to progress tracking**

`questions` (practice module; one row per attempted question, also receives a mirror of every tutor attempt)

| column | type | notes |
|---|---|---|
| id | int pk | |
| kind | enum | `probability` \| `brainteaser` \| `leetcode` |
| source | str(120) | e.g. "TradingInterview", "LeetCode", **"Claude tutor"** for mirrored attempts |
| title | str(200) | problem name |
| topics | JSON list[str] | kebab-case tags; mirrored attempts carry `[<area lower>, <topic slug>]` |
| difficulty | int 1–5 | |
| outcome | enum | `solved` \| `failed` \| `hint` |
| time_minutes | float | |
| language | str | LeetCode only |
| insight | text | key insight / what I missed (renders `$maths$`) |
| url | str | |
| logged_at | datetime (UTC) | |
| day_key | str(10) | logical day |
| review_item_id | int | the app's own SM-2 item, if any (mirrored attempts: none) |

`review_items` (practice SM-2 queue: id, question_id, ease, interval_days, due_day, reps, lapses,
last_result, last_reviewed_day, created_at, updated_at) and `review_log` (one row per review).

`tutor_topics` — editable topic list

| column | notes |
|---|---|
| id | |
| area | `Prob` \| `Stats` \| `Fin` \| `Code` |
| name | display name, e.g. "Conditional/Bayes" |
| slug | derived, unique per area |
| sort_order, active, created_at | |

`tutor_sessions`

| column | notes |
|---|---|
| id | |
| mode | `drill_prob` \| `drill_code` \| `drill_mix` \| `learn` \| `mock` \| `review` \| `explain` \| `diagnostic` |
| goal | text |
| started_at, ended_at | Europe/London-aware in the API |
| day_key | |
| gains, habits_observed | text, set at end |
| next_session_plan | JSON list[str] |
| summary | JSON, computed at end (see `end_session`) |
| imported | bool (came from the JSON import) |

`tutor_attempts`

| column | notes |
|---|---|
| id | the `attempt_id` the tools return |
| session_id | fk |
| topic_id, area | fk + denormalised area |
| item | short problem description (≤ 300 chars) |
| is_variant_of | attempt_id of the original problem, nullable |
| result | `correct` \| `right_idea_flawed` \| `wrong` \| `correct_too_slow` |
| hint_rung | 0–4 (0 unaided … 4 full solution given) |
| time_seconds | nullable |
| target_seconds | |
| error_tags | JSON list ⊆ {SETUP, CONDITIONING, OVERCOUNT, ALGEBRA, APPROX, PATTERN-MISS, DP-STATE, EDGE, COMPLEXITY, SPEED, COMMS} |
| notes | text |
| attempted_at, day_key | |
| interval_days, next_due | review schedule (rule below) |
| superseded_by | later attempt of the same item / variant, nullable |
| question_id | the mirrored `questions` row |

`tutor_mastery` (one row per topic): topic_id, level 0–4, notes, last_seen, next_due, updated_at.
`tutor_habit_notes`: id, text, created_at.

### 3. API endpoints
All under `http://127.0.0.1:8321/api`, JSON in and out, interactive docs at `/api/docs`.

Tutor module (`/api/tutor`):

| method | path | body → response |
|---|---|---|
| GET | `/topics?area=&include_inactive=` | → `[{id, area, name, slug, sort_order, active}]` |
| POST | `/topics` | `{area, name}` → topic (201; 409 duplicate) |
| PATCH | `/topics/{id}` | `{name?, active?, sort_order?}` |
| POST | `/sessions` | `{mode, goal}` → session (201; 409 if one is still open) |
| GET | `/sessions?n=` | newest first, with summaries |
| GET | `/sessions/current` | → the one open session (404 if none) |
| POST | `/sessions/current/end` | same body as below; ends the open session (409 if none) |
| GET | `/sessions/{id}` | |
| POST | `/sessions/{id}/end` | `{gains, habits_observed, next_session_plan[]}` → session incl. `summary` (409 if ended) |
| POST | `/attempts` | `{session_id?, area, topic, item, result, hint_rung, target_seconds, time_seconds?, is_variant_of?, error_tags[], notes?}` → attempt incl. `interval_days`, `next_due`, `question_id` (201; `session_id` omitted or null → the open session, 409 if none; 404 unknown topic with the valid names; 409 session ended; 422 invalid enum with the valid values) |
| GET | `/attempts/due?as_of=` | → due items, oldest first |
| GET | `/mastery` | → one row per active topic |
| PUT | `/mastery` | `{area, topic, level, notes?}` |
| GET | `/error-tags?since=&last_n_sessions=` | → `{counts: {tag: n}, attempts_considered, sessions_considered}` |
| GET / POST | `/habit-notes` | `{text}` |
| POST | `/import` | a session object with `attempts[]` (same fields as `/attempts` minus `session_id`, plus optional `attempted_at`) |

Other modules the tutor touches: `/api/applications` (interview deadlines; `GET /applications/deadlines?days=`,
`POST /applications`, `PATCH /applications/{id}`), `/api/practice/*` (question log, SM-2 queue, topic
stats), `/api/health` (today's `day_key`).

### 4. What the app already tracked vs. the tutor's model
Already there before this integration: a question log (kind, source, topics as free tags, difficulty,
outcome solved/failed/hint, time, insight), per-topic accuracy and weekly trends, an SM-2 review queue
with again/hard/good/easy, focus-session timing, a job-application pipeline with deadlines and stages.

Missing and added as the `tutor` module: areas and an editable per-area topic list; the four-way
result; hint rung; error tags; mastery levels with notes; tutoring sessions with mode/goal/gains/habits/
next plan and a computed summary; the tutor's own review rule and due list; habit notes; a JSON import.
Interview deadlines were **not** duplicated: `add_deadline` writes to the existing applications pipeline.

## B. MCP server

- Code: `backend/mcp_server.py` (Python MCP SDK 2.x, `MCPServer`, stdio transport). It is a thin
  client of the running app's REST API, so the app stays the single writer of the database. If the app
  is not running, every tool returns: "FocusOS is not reachable … start it with `make start`".
- The tutor chat has to run in the Claude Desktop app (or Claude Code), which launches the server
  locally; a browser/cloud Claude chat cannot reach a local MCP server. Claude Desktop is installed and
  connected (verified 2026-11-05 from its logs).
- **Session argument:** `log_attempt` calls from Claude Desktop reached the server without their
  `session_id` argument (`mcp-server-focusos.log`: `Tool 'log_attempt' rejected arguments:
  ['session_id']`), so the tools name it `tutor_session_id` and it is optional: omitted, `log_attempt`
  and `end_session` act on the one open session and fail with "no tutor session is open; call
  start_session first" when there is none. Claude Desktop keeps the MCP server process alive for the
  app's lifetime, so restart Claude Desktop after server code changes.

### Config (`~/Library/Application Support/Claude/claude_desktop_config.json`)
```json
{
  "mcpServers": {
    "focusos": {
      "command": "/Users/<you>/.local/bin/uv",
      "args": ["run", "--directory", "/Users/<you>/Projects/focusos", "python", "-m", "backend.mcp_server"],
      "env": { "FOCUSOS_API_URL": "http://127.0.0.1:8321/api" }
    }
  }
}
```
Both paths must be absolute (Claude Desktop does not expand `~`); `which uv` prints the first one.

### Verify it loads
1. Start FocusOS: `cd ~/Projects/focusos && make start` (leave it running; `scripts/install-launchd.sh` keeps it up at login).
2. Self-test without Claude: `uv run python scripts/tutor_smoke.py` — boots a scratch copy of the app on
   port 8399, launches the MCP server over stdio, starts a session, logs two attempts, ends it and prints
   `get_mastery`. Nothing is written to the real database. (`--live` runs it against the real app.)
3. Open (or restart) Claude Desktop → Settings → Developer: "focusos" should be listed as running. In a new chat
   the tools icon shows 23 tools; ask "list my tutor topics" to see `list_topics` fire.
4. Logs: Claude Desktop → Settings → Developer → Open Logs Folder → `mcp-server-focusos.log` (the server
   logs to stderr only; stdout is the protocol).

### Tools (final argument names)

| tool | arguments | returns |
|---|---|---|
| `start_session` | `mode`, `goal`, `block_id?` (a planned block from `get_day_plan`; links the session and puts the block in progress) | `{tutor_session_id, mode, goal, started_at, block_id, suggested_block?}` — without `block_id`, `suggested_block` is today's study/review block covering now (not linked automatically) |
| `log_attempt` | `area`, `topic`, `item`, `result`, `hint_rung`, `target_seconds`, `tutor_session_id?` (default: the open session), `time_seconds?`, `is_variant_of?`, `error_tags?[]`, `notes?` | `{attempt_id, tutor_session_id, next_due, interval_days, area, topic, question_id}` |
| `end_session` | `gains`, `habits_observed`, `next_session_plan[]` (tutoring notes for next time — **not** a day plan), `tutor_session_id?` (default: the open session), `block_status?` (`done` default / `partial` / `skipped` for the linked block) | summary: `attempts, score (0–1), avg_hint_rung, pct_on_target, by_result, error_tag_counts, topics, duration_minutes` + the session fields |
| `delete_session` | `tutor_session_id` | `{deleted, tutor_session_id}`; only for sessions with **no attempts** (empty planning-only sessions), 409 otherwise |
| `get_mastery` | — | `[{area, topic, slug, level, label, last_seen, next_due, notes}]` |
| `update_mastery` | `area`, `topic`, `level`, `notes?` | the updated row |
| `get_due_items` | `as_of_date?` (default today) | `[{attempt_id, session_id, area, topic, item, result, hint_rung, error_tags, notes, next_due, days_overdue, is_variant_of, interval_days}]`, oldest first |
| `get_error_tag_counts` | `since_date?`, `last_n_sessions?` | `{counts: {tag: n}, attempts_considered, sessions_considered}` |
| `get_recent_sessions` | `n` (default 5) | session summaries, newest first |
| `add_habit_note` / `get_habit_notes` | `text` / — | note / list (oldest first) |
| `add_deadline` / `get_deadlines` | `firm`, `date`, `format` / — | the application row as `{application_id, firm, role, date, stage, days_until, format}` / upcoming interviews soonest first |
| `list_topics` / `add_topic` | `area?` / `area`, `topic` | topics / the new topic |
| `get_stats` | — | Tony's attribute radar: `{computed_at, day_key, attributes: [{attribute_key, name, score (0–100 or null = no data), confidence (0–1), basis}], strengths, weaknesses}` |
| `save_stats_snapshot` | `label?`, `note?` | the saved snapshot `{snapshot_id, taken_at, day_key, label, trigger, values[]}`; use it at the end of a study day |
| `get_stats_history` | `attribute_key` | `{attribute_key, name, points: [{day_key, taken_at, label, trigger, score, confidence}] (oldest first), current}` |
| `set_day_plan` | `date`, `blocks[]` (`{start, end, title, kind?, area?, mode?, notes?, optional?, priority?, topic_slugs?, attempt_ids?, track_key?}`), `summary?`, `work_window_start?`, `hard_stop?`, `deferred_notes?`, `expected_revision?` | **the way to plan a day** (never a session). One plan per date; idempotent: re-calling replaces the still-`planned` blocks and keeps in-progress/done/partial/skipped/moved ones (overlap with an in-progress or finished block → error listing the conflicts); stale `expected_revision` → error carrying the current plan. Returns the plan as `get_day_plan` does, plus `warnings` (outside the window / after the hard stop / an attempt in two blocks) |
| `get_day_plan` | `date?` (default today) | `{date, exists, is_today, revision, status, source, summary, work_window_start, hard_stop, deferred_notes, window, current_block, blocks: [{block_id, start, end, title, kind, area, mode, status, status_note, optional, priority, track_key, notes, topics (with mastery level), items (due/covered), tutor_sessions, actual_start, actual_end, …}], coverage: {due_items_total, scheduled, covered, unscheduled[]}, totals: {planned_minutes, done_minutes, by_area, by_kind}}`; `exists: false` + the due items when there is no plan |
| `update_block` | `block_id`, `status?` (`planned`/`done`/`partial`/`skipped`), `status_note?`, `notes?`, `start?`, `end?`, `title?`, `optional?`, `priority?`, `topic_slugs?`, `attempt_ids?` | the block as `get_day_plan` lists it (re-read after the update); done/partial/skipped fill `actual_end`; `planned` undoes. Topics must be in the block's area (review blocks may mix). Use `start_session(block_id=…)` to put a block in progress |
| `move_block` | `block_id`, `to_date`, `start?`, `end?` | `{original (now moved), moved_to}`; the copy keeps notes/topics/items; without a time it takes its own slot if free, else the first free slot in the target window; breaks/meals never move |
| `carry_over` | `from_date`, `to_date` | `{moved[], unmoved[{block, reason}]}` for every planned/partial work block of `from_date` |

Enum arguments are typed as literals in the tool schema, so the valid values are visible to the tutor;
invalid values are rejected with a message listing them.

### Review rule (computed server-side in `log_attempt`, first match wins)
| condition | next due |
|---|---|
| `wrong`, or hint rung 4 | same day (0 days: it is due at the next session) |
| `right_idea_flawed`, or hint rung 2–3 | +2 days |
| `correct`, rung 0, within target time, **and** `is_variant_of` set | +14 days; +30 when the original attempt had already earned ≥ 14 |
| `correct`, rung 0 | +5 days |
| anything else (`correct` with rung 1, `correct_too_slow`) | +3 days (our addition — the spec did not cover it) |

A new attempt supersedes the attempt it is a variant of, and any earlier attempt of the same item
text in the same topic, so an item appears once in the due list.

### JSON import (fallback)
`uv run python -m backend.cli tutor-import import_session.json` or `POST /api/tutor/import`. The file is
one session object: `{"mode", "goal", "started_at"?, "ended_at"?, "gains"?, "habits_observed"?,
"next_session_plan"?: [], "attempts": [{area, topic, item, result, hint_rung, target_seconds,
time_seconds?, is_variant_of?, error_tags[], notes?, attempted_at?}]}`.

## Changes from the spec, and why
1. **SDK 2.x, `MCPServer` instead of `FastMCP`.** The current Python MCP SDK (2.3) renamed FastMCP to
   `MCPServer`; same decorator style, stdio transport. Pinning `mcp<2` would mean building on a deprecated API.
2. **The server calls the app's API rather than opening the SQLite file.** The app runs migrations,
   seeds, backups and the event bus; a second writer would bypass all of that. Cost: FocusOS must be
   running (clear error otherwise).
3. **Deadlines live in the applications pipeline**, not a new table: an interview at a firm is exactly
   what that pipeline tracks, and the day planner already schedules around those dates. `add_deadline`
   finds the firm's application (creating one if needed), sets the date, moves it to the interview stage
   and appends the format to its notes.
4. **Attempts are mirrored into the app's question log** (`source = "Claude tutor"`) so the day's
   minimum-viable-day count, weak-topic stats and Today page include tutor work. The app's own SM-2
   queue is **not** fed by mirrored attempts (the tutor's rule above is the schedule for them).
   Mapping: Prob/Stats → `probability`, Fin → `brainteaser`, Code → `leetcode`; correct/correct_too_slow
   → solved, right_idea_flawed → hint, wrong → failed.
5. **Rule gap filled**: `correct` with rung 1 and `correct_too_slow` → +3 days.
6. **Mastery auto-bump 0 → 1** on a topic's first attempt (Unseen → Exposed); every other level change
   is the tutor's call through `update_mastery`.
7. **One open session at a time**: `start_session` refuses while another is open (the message names
   it). Historical imports are exempt.
8. **`list_topics` / `add_topic` tools added** so the topic list is editable from the chat as well as
   from the API and `seed/tutor.yaml`. Stats and Fin start with no topics (the spec listed none).
9. **`tutor_session_id` instead of `session_id`, and optional.** Claude Desktop's `log_attempt` calls
   arrived at the server without the `session_id` argument, so the argument is named `tutor_session_id`
   in `log_attempt` and `end_session` and `start_session` returns it under that name too. Omitted, both
   tools act on the one open session (the app enforces a single open session) and return "no tutor
   session is open; call start_session first" when there is none. The API gained the matching
   `GET /tutor/sessions/current`, `POST /tutor/sessions/current/end` and an optional `session_id` on
   `POST /tutor/attempts`; no table changed.
10. **Day plans live in the planner, not in sessions (2026-11-17).** Plans written by a chat used to be
    stored as a session's `next_session_plan`, which created empty "planning only" sessions (two
    duplicates on 2026-11-16) and showed up nowhere by date. `set_day_plan` / `get_day_plan` /
    `update_block` / `move_block` / `carry_over` write and read the app's existing day plan (one per
    date, enforced by the database), the Today page shows it with a date picker, and `start_session`
    takes a `block_id` so the plan and the real sessions stay in sync (`end_session` closes the block
    with `block_status`). `delete_session` removes empty sessions only. The spec's `day_plans` /
    `plan_blocks` tables map onto the planner's `plans` / `plan_blocks`: "study" is the planner's
    `focus` kind, "in_progress" is `active`, a block's `title` is its `action`, and work blocks carry a
    FocusOS `track_key` (derived kind first when omitted: project → `projects`, admin → none, study/review
    from the area) so they can also start the app's focus timer. `next_session_plan` remains for tutoring
    notes only.
11. **2026-11-17 fixes.** `update_block` returns the block re-read as `get_day_plan` lists it (topics and
    items were empty in the response before). Topic slugs from another area are refused with "topic(s) X
    (area Prob) don't match block area Code" instead of "unknown topic slug"; `review` blocks may mix areas.
    Project blocks no longer land on `leetcode` and admin blocks no longer on `applications`.
