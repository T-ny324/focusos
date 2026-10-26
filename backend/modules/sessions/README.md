# sessions

Focus timer (Pomodoro 25/5, deep-work 50/10, free-run), per-session intention, pause/resume, distraction log
(one keystroke, timer keeps running), self-rated focus and outcome. **M1: implemented.**

## Public interface
`service.SessionsService(session)` and `schemas.*`. The server owns `started_at`; the browser only ticks.
Errors (all in `service.py`): `SessionNotFoundError` (404), `SessionStateError` (409),
`SessionConflictError(SessionStateError)` with `.current_id` (409), `SessionValidationError` (422).

Service methods: `start`, `current`, `get`, `update`, `pause`, `resume`, `log_distraction`,
`log_distraction_current`, `finish`, `today_summary`, `list_range`, `minutes_by_track`, `focus_by_hour_dow`.

## Tables
`focus_sessions` (one row per session; `preset_kind`/`work_minutes`/`break_minutes` are exposed as
`SessionOut.preset`) and `distractions` (FK `session_id`, cascade delete). `track_key` is a plain string and
`plan_block_id` an opaque nullable int: this is a leaf module with no foreign keys into other modules.

## Endpoints (prefix `/api/sessions`)
| Method | Path | Notes |
|---|---|---|
| POST | `` | `SessionStart` → 201 `SessionOut`; 409 if a session is running/paused (detail names its id) |
| GET | `` | `?start=&end=` inclusive day keys → `list[SessionOut]` (any state). Both default to today; `end` alone lists that day, `start` alone runs to today |
| GET | `/current` | `SessionOut` or `null` |
| POST | `/current/distractions` | `DistractionCreate` → 201 `DistractionOut`; 404 when nothing is open (for Raycast/Shortcuts hotkeys) |
| GET | `/today` | `?day_key=` → `TodaySummary` (default today) |
| GET | `/heatmap` | `?start=&end=` → `list[HourDowCell]`; defaults to the last 28 days |
| GET | `/{id}` | 404 unknown |
| PATCH | `/{id}` | `SessionUpdate` (intention/notes), any state; `notes: null` clears |
| POST | `/{id}/pause` · `/{id}/resume` | 409 on illegal transition |
| POST | `/{id}/distractions` | 201 `DistractionOut`; 409 unless running/paused |
| POST | `/{id}/finish` | `SessionFinish` → `SessionOut`; 409 if already finished; 422 if `ended_at` < `started_at` |

Malformed day keys on any query → 422; `start` > `end` → 422.

## Events
- Publishes (after commit): `SessionStarted` (start), `DistractionLogged` (each distraction),
  `SessionCompleted` (finish: planned/actual minutes, rating, outcome, interruptions, `plan_block_id`,
  `distractions` = count of distraction rows).
- Consumes: none. (`plan_block_id` is an opaque int; the planner subscribes to `SessionCompleted`.)

## Rules
- Exactly one running/paused session at a time; `start` raises `SessionConflictError` → 409.
- State machine: `pause` only from running; `resume` only from paused (adds `now − paused_at` to
  `paused_seconds`); `finish` from running or paused (an open pause is closed at `ended_at`); `update` in
  any state.
- `actual_minutes = round(((ended_at − started_at) − paused_seconds) / 60)`, minimum 1. `ended_at` defaults
  to now; a naive `ended_at` is taken as UTC.
- `day_key` is fixed at start from `started_at` using the 04:00 rollover (a session started 03:59 and finished
  04:30 stays on the previous day).
- Presets: `pomodoro`/`deepwork` fill missing `work_minutes`/`break_minutes` from prefs `presets`
  (`core.prefs.PrefsService.preset`, fallback 25/5 and 50/10); `free` keeps them `None`. `planned_minutes`
  defaults to the resolved `work_minutes` (so `None` for an open-ended free run).
- Distractions can only be logged on running/paused sessions; the timer never stops.
- `today_summary`: finished sessions of the day only (`focus_minutes`, `sessions`, `by_track` sorted by
  minutes desc, `distractions` of those sessions, `avg_focus_rating`), plus `current_session_id` (the open
  session, whichever day it belongs to) and `target_minutes` from prefs `daily_focus_target_minutes`
  (300 if unset).
- `minutes_by_track` / `focus_by_hour_dow` cover finished sessions whose `day_key` is in `[start, end]`;
  the heatmap buckets by `core.clock.local_hour_dow(started_at)` and omits empty cells.

## Tests
`uv run pytest backend/modules/sessions -q` — `tests/conftest.py` provides a `clock` fixture that patches
`service.now_utc` so timer maths and day keys are deterministic.
