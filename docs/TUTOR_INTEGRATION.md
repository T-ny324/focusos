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
| topics | JSON list[str] | kebab-case tags; mirrored attempts carry `[<track slug>, <topic slug>]` (only attempts on tracks whose `plan_track_key` is probability / brainteasers / leetcode are mirrored) |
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

`tutor_tracks` — learning tracks (2026-11-25; they replaced the fixed Prob/Stats/Fin/Code areas)

| column | notes |
|---|---|
| id | |
| name, slug | slug derived from the name, unique, never changes (use it as `track` in the tools) |
| status | `active` \| `archived` (archiving keeps every topic, attempt, level and snapshot) |
| weight | share of the overall progress (default 1.0) |
| target_level | the mastery level that counts as 100 % for a topic (default 4) |
| plan_track_key | FocusOS priority track (`tracks.key`) day plans and the practice mirror file this work under, nullable |
| description, colour, icon, sort_order, created_at, archived_at | |

`tutor_topics` — editable topic list, one track each

| column | notes |
|---|---|
| id | |
| track_id | fk → `tutor_tracks` |
| name | display name, e.g. "Conditional/Bayes" |
| slug | derived, unique per track |
| sort_order, active (false = archived), archived_at, created_at | |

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
| topic_id | fk (the track comes through the topic) |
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
| GET | `/tracks?include_archived=` | → `[{id, name, slug, status, weight, target_level, plan_track_key, sort_order, topics_active, topics_archived, …}]` |
| POST | `/tracks` | `{name, description?, weight?, target_level?, plan_track_key?}` → track (201; 409 duplicate; 422 unknown plan_track_key) |
| PATCH | `/tracks/{ref}` | only the fields sent; `ref` = slug or name |
| POST | `/tracks/{ref}/archive` · `/restore` | |
| GET | `/progress?include_archived=` | → `{overall, tracks: [{slug, name, status, progress, mean_level, topics, topics_seen, attempts, topic_levels[]}]}` |
| GET | `/topics?track=&include_archived=` | → `[{id, track_id, track, name, slug, sort_order, active, archived, …}]` |
| POST | `/topics` | `{track, name}` → topic (201; 404 unknown track; 409 duplicate in the track) |
| PATCH | `/topics/{ref}` | `{name?, active?, sort_order?}`; `ref` = id, name, slug or `track:slug` |
| POST | `/topics/{ref}/move` · `/archive` · `/restore` | move: `{track}` (409 slug clash) |
| POST | `/sessions` | `{mode, goal}` → session (201; 409 if one is still open) |
| GET | `/sessions?n=` | newest first, with summaries |
| GET | `/sessions/current` | → the one open session (404 if none) |
| POST | `/sessions/current/end` | same body as below; ends the open session (409 if none) |
| GET | `/sessions/{id}` | |
| POST | `/sessions/{id}/end` | `{gains, habits_observed, next_session_plan[]}` → session incl. `summary` (409 if ended) |
| POST | `/attempts` | `{session_id?, topic, track?, item, result, hint_rung, target_seconds, time_seconds?, is_variant_of?, error_tags[], notes?}` → attempt incl. `track`, `interval_days`, `next_due`, `question_id` (201; `session_id` omitted or null → the open session, 409 if none; 404 unknown topic with the valid names; 409 session ended or archived topic/track; 422 invalid enum with the valid values) |
| GET | `/attempts/due?as_of=&include_archived=` | → due items, oldest first (active tracks and topics by default) |
| GET | `/mastery?include_archived=` | → one row per active topic of the active tracks (+ archived ones, flagged, on request) |
| PUT | `/mastery` | `{topic, level, notes?, track?}` |
| GET | `/error-tags?since=&last_n_sessions=&include_archived=` | → `{counts: {tag: n}, attempts_considered, sessions_considered}` |
| GET / POST | `/habit-notes` | `{text}` |
| POST | `/import` | a session object with `attempts[]` (same fields as `/attempts` minus `session_id`, plus optional `attempted_at`) |

Other modules the tutor touches: `/api/applications` (interview deadlines; `GET /applications/deadlines?days=`,
`POST /applications`, `PATCH /applications/{id}`), `/api/practice/*` (question log, SM-2 queue, topic
stats), `/api/health` (today's `day_key`).

### 4. What the app already tracked vs. the tutor's model
Already there before this integration: a question log (kind, source, topics as free tags, difficulty,
outcome solved/failed/hint, time, insight), per-topic accuracy and weekly trends, an SM-2 review queue
with again/hard/good/easy, focus-session timing, a job-application pipeline with deadlines and stages.

Missing and added as the `tutor` module: learning tracks (editable, weighted, archivable; areas until
2026-11-25) with an editable per-track topic list; the four-way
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
   the tools icon shows 31 tools; ask "list my learning tracks" to see `list_tracks` fire.
4. Logs: Claude Desktop → Settings → Developer → Open Logs Folder → `mcp-server-focusos.log` (the server
   logs to stderr only; stdout is the protocol).

### Tools (final argument names)

| tool | arguments | returns |
|---|---|---|
| `start_session` | `mode`, `goal`, `block_id?` (a planned block from `get_day_plan`; links the session and puts the block in progress) | `{tutor_session_id, mode, goal, started_at, block_id, suggested_block?}` — without `block_id`, `suggested_block` is today's study/review block covering now (not linked automatically) |
| `log_attempt` | `topic` (name, slug or `track:slug`), `item`, `result`, `hint_rung`, `target_seconds`, `tutor_session_id?` (default: the open session), `track?` (slug or name, to disambiguate), `time_seconds?`, `is_variant_of?`, `error_tags?[]`, `notes?` | `{attempt_id, tutor_session_id, next_due, interval_days, track, topic, question_id}`; an archived topic/track is refused with the restore call to make |
| `end_session` | `gains`, `habits_observed`, `next_session_plan[]` (tutoring notes for next time — **not** a day plan), `tutor_session_id?` (default: the open session), `block_status?` (`done` default / `partial` / `skipped` for the linked block) | summary: `attempts, score (0–1), avg_hint_rung, pct_on_target, by_result, error_tag_counts, topics, duration_minutes` + the session fields |
| `delete_session` | `tutor_session_id` | `{deleted, tutor_session_id}`; only for sessions with **no attempts** (empty planning-only sessions), 409 otherwise |
| `get_mastery` | `include_archived?` | `[{topic_id, track, topic, slug, level, label, last_seen, next_due, notes, attempts, archived}]` for the active tracks' active topics (all, flagged, with the flag) |
| `update_mastery` | `topic`, `level`, `notes?`, `track?` | the updated row |
| `get_due_items` | `as_of_date?` (default today), `include_archived?` | `[{attempt_id, session_id, track, topic, item, result, hint_rung, error_tags, notes, next_due, days_overdue, is_variant_of, interval_days}]`, oldest first, active tracks/topics only by default |
| `get_error_tag_counts` | `since_date?`, `last_n_sessions?`, `include_archived?` | `{counts: {tag: n}, attempts_considered, sessions_considered}` |
| `list_tracks` | `include_archived?` | `[{slug, name, status, description, weight, target_level, sort_order, plan_track_key, topics_active, topics_archived, archived_at}]` in sort order |
| `add_track` / `update_track` | `name`, `description?`, `weight?`, `target_level?`, `plan_track_key?` / `track`, editable fields | the track (slug derived from the name, never changes) |
| `archive_track` / `restore_track` | `track` | the track; archiving keeps everything and removes the track from progress, mastery, due items, error tags and plans until restored |
| `move_topic` / `archive_topic` / `restore_topic` | `topic`, `new_track` / `topic` / `topic` | the topic `{topic_id, track, name, slug, archived, sort_order}` |
| `get_recent_sessions` | `n` (default 5) | session summaries, newest first |
| `add_habit_note` / `get_habit_notes` | `text` / — | note / list (oldest first) |
| `add_deadline` / `get_deadlines` | `firm`, `date`, `format` / — | the application row as `{application_id, firm, role, date, stage, days_until, format}` / upcoming interviews soonest first |
| `list_topics` / `add_topic` | `track?`, `include_archived?` / `track`, `topic` | topics / the new topic (`track` is validated against the existing tracks, slug or name) |
| `get_stats` | `include_archived?` | `{computed_at, day_key, overall_progress, tracks: [{track, name, status, progress, mean_level, topics, topics_seen, attempts, weight, target_level}], attributes: [{attribute_key, name, score (0–100 or null = no data), confidence (0–1), basis}], strengths, weaknesses}`; archived tracks only on request and never in `overall_progress` |
| `save_stats_snapshot` | `label?`, `note?` | the saved snapshot `{snapshot_id, taken_at, day_key, label, trigger, values[]}`; use it at the end of a study day |
| `get_stats_history` | `attribute_key` or `track` (exactly one) | `{attribute_key, name, points: [{day_key, taken_at, label, trigger, score, confidence}] (oldest first), current}` or `{track, name, points: [{day_key, taken_at, label, trigger, progress, mean_level, topics, topics_seen}], current}` (snapshots before 2026-11-25 carry no track figures) |
| `set_day_plan` | `date`, `blocks[]` (`{start, end, title, kind?, learning_track?, mode?, notes?, optional?, priority?, topic_slugs?, attempt_ids?, track_key?}`), `summary?`, `work_window_start?`, `hard_stop?`, `deferred_notes?`, `expected_revision?` | **the way to plan a day** (never a session). One plan per date; idempotent: re-calling replaces the still-`planned` blocks and keeps in-progress/done/partial/skipped/moved ones (overlap with an in-progress or finished block → error listing the conflicts); stale `expected_revision` → error carrying the current plan. Returns the plan as `get_day_plan` does, plus `warnings` (outside the window / after the hard stop / an attempt in two blocks) |
| `get_day_plan` | `date?` (default today) | `{date, exists, is_today, revision, status, source, summary, work_window_start, hard_stop, deferred_notes, window, current_block, blocks: [{block_id, start, end, title, kind, learning_track, mode, status, status_note, optional, priority, track_key, notes, topics (with track, mastery level, archived flag), items (due/covered), tutor_sessions, actual_start, actual_end, …}], coverage: {due_items_total, scheduled, covered, unscheduled[]}, totals: {planned_minutes, done_minutes, by_track, by_kind}}`; `exists: false` + the due items when there is no plan |
| `update_block` | `block_id`, `status?` (`planned`/`done`/`partial`/`skipped`), `status_note?`, `notes?`, `start?`, `end?`, `title?`, `optional?`, `priority?`, `topic_slugs?`, `attempt_ids?`, `learning_track?` | the block as `get_day_plan` lists it (re-read after the update); done/partial/skipped fill `actual_end`; `planned` undoes. Topics must be in the block's learning track (review blocks may mix; archived topics are refused). Use `start_session(block_id=…)` to put a block in progress |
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
   Mapping (since 2026-11-25, by the track's `plan_track_key`): probability → `probability`, brainteasers →
   `brainteaser`, leetcode → `leetcode`, anything else → not mirrored; correct/correct_too_slow → solved,
   right_idea_flawed → hint, wrong → failed.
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
12. **2026-11-25 learning tracks.** The fixed areas are gone. Topics belong to editable tracks
    (`list_tracks`; slug or name wherever a tool takes `track`); progress, mastery, due items, error tags,
    the stats radar and day plans cover ACTIVE tracks and topics only; `include_archived` brings the rest
    back; archiving never deletes. `log_attempt` takes `topic` (+ optional `track`) and refuses archived
    topics naming `restore_topic` / `restore_track`. `get_stats` adds `overall_progress` and per-track
    progress (topic = min(1, level/target_level); track = mean over active topics; overall = weight-weighted
    mean); `save_stats_snapshot` freezes them; `get_stats_history(track=…)` reads them back. Plan blocks
    carry `learning_track` instead of `area`; topics of a non-review block must share one track; `track_key`
    derives from the track's `plan_track_key`. Migration `7d2e4f1a9c03` mapped the old topics by name
    prefix (ML:, C++:, Scratch:, CUDA:, Agents:) into six active tracks and archived Probability (quant) and
    Quant finance; the prefixes were stripped from the topic names and slugs (`ml-training-loop` →
    `training-loop`; the old prefixed slugs still resolve, and a learning-track slug passed as
    `track_key` is treated as `learning_track`).
    **Restart Claude Desktop after a FocusOS upgrade that touches the tools.** It keeps the MCP server
    process alive for its whole lifetime, so the old tool code and schemas stay in use: on 2026-11-25 the
    stale process failed on every plan block with links (its formatter read the removed `area` field),
    did not know `learning_track`, and still described the old track names. Symptoms: tool errors
    mentioning `area`, `get_day_plan` blocks without `learning_track`, `totals.by_track = {"none": …}`.
