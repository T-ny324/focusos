# planner

The day as time blocks. Each block is an implementation intention ("At 09:00 I will finish Q1–Q5 of
TradingInterview probability set 3 at my desk"). Manual editor in M1; rule-based draft generation in M2;
PlannerAgent proposals in M4 land here via `save_plan(source=AGENT)`. **M1: implemented.**

## Public interface
`service.PlannerService(session)` and `schemas.*`. Errors (all in `service.py`):
`PlanNotFoundError` / `BlockNotFoundError` (404), `BlockStateError` (409). `start_block` and
`smallest_next_action(start_now=True)` let sessions' `SessionConflictError` / `SessionStateError` (409)
through; an unknown `track_key` raises tracks' `TrackNotFoundError` (404); impossible input (end not
after start, malformed day key) raises `ValueError` (422).

Service methods: `get_plan`, `save_plan`, `next_block`, `start_block`, `skip_block`,
`smallest_next_action`, `mvd_status`, `completion_stats`; `generate_draft` is M2 (`NotImplementedError`).
`implementation_intention(start, action, place)` is a public pure helper.

## Tables
- `plans`: one row per logical day (`day_key` unique), `status` (draft/active/closed), `source`
  (manual/rule/agent), `available_minutes`, timestamps.
- `plan_blocks`: FK `plan_id` (cascade), `order`, `start_time`/`end_time` (wall-clock `Time` inside the
  logical day), `planned_minutes`, `track_key` (plain string), `action`, `place`, `kind`, `preset`
  (nullable → the track's default), `status`, `skip_reason`, `skip_note`, `session_id` (opaque int),
  `actual_minutes`, `review_item_ids` (JSON list, for M2 review blocks), timestamps.

## Endpoints (prefix `/api/planner`)
| Method | Path | Notes |
|---|---|---|
| GET | `/plan?day_key=` | `PlanOut` or `null`; `day_key` defaults to today |
| POST | `/plan/copy` | M1 | `PlanCopyRequest` → copies a day's blocks into another day as new planned blocks (append; `replace` drops the target's untouched planned blocks); 404 no source plan, 422 same day |
| PUT | `/plan` | `PlanSave` → `PlanOut` (upsert, see rules); 404 unknown track or block id; 422 bad times |
| GET | `/next?day_key=` | `NextBlock`: first planned block, minutes until it starts, overdue flag |
| POST | `/blocks/{id}/start` | `BlockOut`; starts a focus session; 409 if not planned or a session is open |
| POST | `/blocks/{id}/skip` | `SkipRequest` → `BlockOut`; 409 unless planned |
| POST | `/blocks/{id}/smallest` | `SmallestNextAction` → the **new** `BlockOut`; 409 if `start_now` and a session is open |
| GET | `/mvd?day_key=` | `MvdStatus` |
| GET | `/stats?start=&end=` | `CompletionStats`; `end` defaults to today, `start` to six days earlier |

Malformed day keys → 422; `start` > `end` → 422. `POST /generate` (M2) is not mounted.

## Rules
- **save_plan** upserts the plan for `day_key` (default today). Blocks with an `id` that belongs to
  that plan are updated in place and keep their `status`, `session_id`, `actual_minutes` and skip
  fields; blocks without an id are created as `planned`; existing blocks missing from the payload are
  deleted only if they are `planned` or `skipped` (active/done/partial blocks are kept). An id that is
  not part of the plan → `BlockNotFoundError`. Every block needs `end_time` ≥ `start_time` + 1 minute
  (midnight-crossing blocks are not supported in M1) and an existing track. Blocks are renumbered by
  `start_time`; `planned_minutes = end − start`; `BlockIn.est_minutes` is accepted but unused until the
  M2 generator. `available_minutes` defaults to prefs `budget_minutes` for the weekday on creation and
  is kept on update unless given. `source` comes from the payload. `PlanCreated` is published only when
  the plan row is new. `PlanOut.planned_minutes` sums every block.
- **Plan status**: `draft` while every block is planned (and on creation), `active` once any block has
  left `planned` (start or skip), `closed` once every block is done/partial/skipped. Recomputed on each
  change; a save that adds a planned block to a closed plan reopens it.
- **Implementation intention**: `"At HH:MM I will <action>"` + `" at <place>"` when `place` is set
  (`BlockOut.implementation_intention`).
- **next_block**: the first `planned` block in plan `order` (start-time order, except a smallest-action
  block sits right before its stuck block). `starts_in_minutes` is floored minutes from now (local) to
  its start on the plan's day — times before the 04:00 rollover count as the next calendar date —
  negative when already passed; `is_overdue = starts_in_minutes < 0`. `block` is null without a plan or
  planned blocks.
- **start_block** (the < 5 s button): only `planned` blocks (409 otherwise). Calls
  `SessionsService.start(SessionStart(track_key, intention=action, preset=TimerPreset(kind=block.preset
  or track.default_preset), plan_block_id, planned_minutes))`; a session already open raises sessions'
  `SessionConflictError` and the block is untouched. On success: block `active`, `session_id` set,
  `BlockStarted` published.
- **skip_block**: `planned` only. An `active` block → 409 "finish its session first"; skipped/done →
  409. Sets `skipped` + reason + note and publishes `BlockSkipped(block_id, plan_id, track_key, reason,
  note, planned_minutes, day_key)`.
- **smallest_next_action** ("what's the 2-minute version?"): inserts a new `focus` block on the same
  track with `action=text`, `start_time` = now (local, to the minute), `end_time` = now + `minutes`
  (default 5), `planned_minutes = minutes`, `place` copied, `preset = free` (so the session is a
  free-run with `planned_minutes` = the short target), ordered immediately before the stuck block. With
  `start_now` (default) it is started at once via the same path as `start_block`; if a session is
  already open the insertion is rolled back and the 409 propagates. Returns the **new** block; the stuck
  block is left as it was. The agents module calls this when a CoachAgent proposal is accepted.
- **SessionCompleted handler** (`register_events`): when the event carries a `plan_block_id` whose block
  is `active`, status becomes `done` for outcome `done`, otherwise `partial` (partial/abandoned);
  `actual_minutes` is recorded; the plan status is refreshed; `BlockCompleted(block_id, plan_id,
  track_key, planned_minutes, actual_minutes, partial, day_key)` is published. Opens its own session and
  never raises (failures are logged). Sessions not linked to a block, or linked to a non-active block,
  are ignored.
- **mvd_status**: prefs `minimum_viable_day` (default `{"questions": {"probability": 3, "leetcode": 1},
  "habits_all": true, "focus_minutes": 0}`). One requirement per question kind with target > 0
  (`"3 probability questions"`, actual from `PracticeService.counts_by_kind`; an unknown kind shows with
  actual 0 so the typo is visible); `"all habits checked"` (actual = checked, target = active total from
  `HabitsService.checked_count`, met when checked == total) unless `habits_all` is false; `"N focus
  minutes"` from `SessionsService.today_summary().focus_minutes` only when the target is > 0.
  `met` = every requirement met (vacuously true with none).
- **completion_stats(start, end)**: blocks of every plan with `day_key` in the inclusive range:
  `planned` (all blocks), `done`, `partial`, `skipped`, `completion_rate = (done + 0.5·partial) /
  planned` (0.0 when empty, rounded to 4 dp), `planned_minutes` (all blocks), `actual_minutes` (done +
  partial), `top_skip_reasons` as `[(reason, count)]` sorted by count desc then reason.
- `now_utc`, `now_local` and `today_key` are imported by name into `service.py` (and `today_key` into
  `router.py`) so tests can monkeypatch them.

## Events
- Publishes (after commit): `PlanCreated` (new plan row only), `BlockStarted`, `BlockSkipped`,
  `BlockCompleted` (from the handler).
- Consumes: `SessionCompleted` (marks block done/partial, records actual minutes).

## Depends on (service interfaces only)
sessions (`start`, `current`, `today_summary`, `SessionStateError`), practice (`counts_by_kind`),
tracks (`get_track`, `TrackNotFoundError`), habits (`checked_count`), `core.prefs`. M2 adds
applications (deadlines) and profile (`best_hours`).

## Tests
`uv run pytest backend/modules/planner -q` — `tests/conftest.py` provides `clock` (freezes planner and
sessions time), `seeded` (tracks/habits/prefs created through their own services) and `svc`; endpoint
tests run through `client` with the real seed and the handler registered by the app lifespan.

### Delete a plan
`DELETE /plan?day_key=` removes the day's plan and every block, history included (the explicit "start over"). 404 when there is no plan; 409 while a block is active (finish its session first).
