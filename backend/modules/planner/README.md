# planner

The day as time blocks. Each block is an implementation intention ("At 09:00 I will finish Q1–Q5 of
TradingInterview probability set 3 at my desk"). Manual editor in M1; rule-based draft generation in M2;
PlannerAgent proposals in M4 land here via `save_plan(source=AGENT)`. **M1: implemented; M2 `generate_draft` implemented.**

## Public interface
`service.PlannerService(session)` and `schemas.*`. Errors (all in `service.py`):
`PlanNotFoundError` / `BlockNotFoundError` (404), `BlockStateError` (409). `start_block` and
`smallest_next_action(start_now=True)` let sessions' `SessionConflictError` / `SessionStateError` (409)
through; an unknown `track_key` raises tracks' `TrackNotFoundError` (404); impossible input (end not
after start, malformed day key) raises `ValueError` (422).

Service methods: `get_plan`, `save_plan`, `next_block`, `start_block`, `skip_block`,
`smallest_next_action`, `mvd_status`, `completion_stats`; `generate_draft` (M2, see below).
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
| POST | `/plan/copy` | `PlanCopyRequest` → copies a day's blocks into another day as new planned blocks (append; `replace` drops the target's untouched planned blocks); 404 no source plan, 422 same day |
| PUT | `/plan` | `PlanSave` → `PlanOut` (upsert, see rules); 404 unknown track or block id; 422 bad times |
| POST | `/generate` | `GenerateRequest` → `GenerateResult { plan: PlanOut, unplaced_top3: list[str], dropped_minutes: int }`; **201** when the plan row is new, 200 when `replace` regenerated it; 409 `BlockStateError`; 422 `ValueError` |
| GET | `/next?day_key=` | `NextBlock`: first planned block, minutes until it starts, overdue flag |
| POST | `/blocks/{id}/start` | `BlockOut`; starts a focus session; 409 if not planned or a session is open |
| POST | `/blocks/{id}/skip` | `SkipRequest` → `BlockOut`; 409 unless planned |
| POST | `/blocks/{id}/smallest` | `SmallestNextAction` → the **new** `BlockOut`; 409 if `start_now` and a session is open |
| GET | `/mvd?day_key=` | `MvdStatus` |
| GET | `/stats?start=&end=` | `CompletionStats`; `end` defaults to today, `start` to six days earlier |

Malformed day keys → 422; `start` > `end` → 422.

## Rules
- **save_plan** upserts the plan for `day_key` (default today). Blocks with an `id` that belongs to
  that plan are updated in place and keep their `status`, `session_id`, `actual_minutes` and skip
  fields; blocks without an id are created as `planned`; existing blocks missing from the payload are
  deleted only if they are `planned` or `skipped` (active/done/partial blocks are kept). An id that is
  not part of the plan → `BlockNotFoundError`. Every block needs to last at least 1 minute and needs
  an existing track. A block may cross midnight only if it ends before the 04:00 rollover (e.g.
  23:30–00:30 is fine, 23:30–04:30 is not); times before the rollover sort at the end of the day. Blocks are renumbered by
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
applications (`unsent_deadlines`, `sent_count`), braingym (`minutes_by_track`), tracks (`log_minutes_by_track`), profile (`best_hours`), practice (`due_reviews`) and sessions (`by_track`).

## Tests
`uv run pytest backend/modules/planner -q` — `tests/conftest.py` provides `clock` (freezes planner and
sessions time), `seeded` (tracks/habits/prefs created through their own services) and `svc`; endpoint
tests run through `client` with the real seed and the handler registered by the app lifespan.

## Draft generation (M2)
`generate_draft(GenerateRequest)` gathers inputs and calls the pure `draft.build_draft(DraftInput) ->
list[BlockIn]` (no DB), then `save_plan(..., source=RULE)`; every block is `planned`, so the plan is a
`draft`. `place` is left empty; `BlockIn.est_minutes` = planned minutes.

1. **Target** = `day_key` or today. **Budget** = `available_minutes` or prefs `budget_minutes[weekday]`
   (negative → 422). **Window** = `window_start`/`window_end` or prefs `plan_window` (end <= start →
   `ValueError`/422). Nothing is scheduled outside the window; if the budget exceeds the window the draft
   stops at the window end. **Today starts from now**: when the target day is today (`today_key()`), the
   effective window start is `max(window_start, now_local rounded up to the next 5 minutes)`; if that
   leaves < 15 minutes the call raises `ValueError("the planning window for today has already closed")`
   (422). Other days ignore the clock.
2. **Existing plan**: none → create. All blocks `planned` → `BlockStateError` (409) unless `replace=true`
   (planned blocks are replaced via `save_plan`; same plan id, 200). The 409 reads `"a manual plan for
   {day} already exists; pass replace=true to regenerate it"` when the plan's `source` is manual and
   `"a rule-generated draft for {day} already exists; ..."` otherwise. Any block beyond `planned`
   (started, done, skipped) → always 409 `"the plan for {day} is in progress; edit it instead"`.
3. **Fixed blocks** are charged against the budget in priority order (review → MVD → applications →
   Tier 3 protected) and **dropped** whole when they do not fit what is left; their minutes are returned
   as `dropped_minutes`, together with the minutes lost to the window rule (a block shortened or dropped
   at the window end). `available_minutes=0` therefore gives an empty plan with `dropped_minutes > 0`.
   a. *Review* (`kind=review`, pomodoro): one block per question kind with due items, on that kind's track
   (probability→`probability`, brainteaser→`brainteasers`, leetcode→`leetcode`; missing track skipped);
   minutes = clamp(4 × count, 10, 45); `review_item_ids` = the due ids (up to 500);
   `"Review N due <kind> questions"` (`"Review 1 due <kind> question"`).
   b. *Minimum viable day* (focus): per `minimum_viable_day.questions` kind with target > 0 and an
   existing track, one block of the track preset's work length (pomodoro 25 / deepwork 50 / free 30, prefs
   `presets`), `"3 probability questions"` / `"1 leetcode question"`; skipped when a review block covers
   that track.
   c. *Applications* (admin, track `applications`): only **not-yet-sent** applications count for the
   deadline trigger and the "due:" list (`ApplicationsService.unsent_deadlines(day_key, 7)`: deadline <=
   plan day + 7, overdue-but-unsent included). Fires when `sent_count(day) < applications_per_day` (prefs,
   default 1) or any such deadline exists; 45 min, `"Send 1 application"` / `"Send 2 applications"`
   (k = quota left, at least 1) + `" · due: Company (YYYY-MM-DD), …"` for up to 3 nearest deadlines. A
   sent application with a past deadline never forces the block.
   d. *Tier 3 protected* (focus, `free`): `tier3_protected_minutes` on the Tier 3 track with the largest
   weekly deficit; `"<name> — protected brain-gym time"`.
4. **Deficit allocation** of the remaining budget. Per active track: **done = focus sessions + curriculum/
   project logs + brain-gym logs** over the ISO week up to and including the plan day (`SessionsService.by_track`
   + `TracksService.log_minutes_by_track` + `BraingymService.minutes_by_track`). A focus session that is
   also logged as project work counts twice — log one or the other. `deficit = max(0, target − done − minutes
   given by step 3)`; `per_day = ceil(deficit / days_left)` (days_left = target day..Sunday inclusive);
   score = `tier_weight × track.weight × deficit / target` (0 when target is 0; zero scores are never
   picked). Repeatedly give the best score (ties: lower tier, then track order) one block of its preset
   work length, capped at its remaining allowance and the remaining budget; < 15 min → that track is done
   for today. Scores are recomputed after each block. Stops when budget < 15 or nobody has allowance.
   Action: `"<name>: continue weekly target (<done>/<target> min done)"`.
5. **top3** (free text): an entry matches a track when the track key or name appears in it
   (case-insensitive; longest match wins). A matched entry becomes the **action verbatim** (it already
   names the track, so no `"<track>: "` prefix) of that track's next unused deficit-allocated block: two
   entries for one track take its first and second blocks. If the track has no block left, a new
   preset-length block is created when >= 15 budget minutes remain, otherwise the entry is reported.
   **Unmatched entries are never pinned to a track**: `GenerateResult.unplaced_top3` returns every entry
   without a block (unmatched, no budget, or its block fell outside the window) verbatim and in input
   order. **Limitation**: substring matching; the M4 PlannerAgent does it with judgement.
6. **Scheduling**: order = review, Tier 1 focus, applications admin, Tier 2, Tier 3 last. Blocks are
   placed from the (effective) window start, with the preset's break (5 pomodoro / 10 deepwork / 5 free;
   `free` and admin use the track default or 5) as a gap, plus a 45-minute lunch gap at the first block
   boundary at or after 13:00 when the window spans 13:00. With `best_hours().confidence > 0` (M3) each
   Tier 1 focus block is anchored to the first free slot in the best-ranked hours inside the window and the
   other blocks fill the earliest free gaps (lunch 13:00–13:45 reserved). A block that would cross the
   window end is shortened to the time left if that is >= 15 minutes (or its own length is shorter),
   otherwise dropped (fixed blocks' lost minutes go to `dropped_minutes`).
7. Prefs read: `budget_minutes`, `plan_window`, `presets`, `tier_weights`, `tier3_protected_minutes`,
   `minimum_viable_day`, `applications_per_day` (new, default 1).

### Delete a plan
`DELETE /plan?day_key=` removes the day's plan and every block, history included (the explicit "start over"). 404 when there is no plan; 409 while a block is active (finish its session first).

## Day plans (2026-11): the chat's plan tools and the Today view
A Claude chat used to store a day's schedule as a tutor session's `next_session_plan`, which created
empty "planning only" sessions and duplicates. The plan now lives here: **one plan per `day_key`**
(the unique column), written in one idempotent call, shown on Today by date, with per-block status,
links to tutor topics / due items / tutor sessions, and carry-over. Everything below extends the
existing tables; `plans` and `plan_blocks` are the spec's `day_plans` / `plan_blocks`.

### Vocabulary
- A block's **title** is `action`; its detailed instructions (targets, checks, what to say aloud) are
  `notes` (≤ 4000 chars, rendered with code spans in the UI).
- **Kinds**: `focus` (= the spec's "study"), `review`, `habit`, `admin`, `project` are **work kinds**
  (`core.types.WORK_BLOCK_KINDS`); `break`, `meal`, `unavailable`, `stop` are not.
- **Statuses**: `planned`, `active` (= "in progress": a focus or tutor session is running on it),
  `done`, `partial`, `skipped`, `moved` (carried over; `moved_to_block_id` points at the copy).
- `learning_track` (a tutor learning-track slug or name, stored as the slug; omitted, the first
  linked topic's track) and `mode` (tutor session modes) are the tutor's vocabulary.
- `optional` (cut first when the day overruns), `priority` 1–3 (1 = must do), `status_note`,
  `actual_start` / `actual_end` (UTC, filled from sessions or when a terminal status is set),
  `external_id` (calendar-sync seam, never written in v1).
- **Plan header**: `summary`, `work_window_start`, `hard_stop`, `deferred_notes`, `revision` (+1 on
  every change to the plan or its blocks), `source` gains `chat` and `carryover` (`manual` = app).

### Tables (additions)
- `plans`: `summary` String(300) null, `work_window_start` Time null, `hard_stop` Time null,
  `deferred_notes` Text null, `revision` int not null default 0.
- `plan_blocks`: `track_key` becomes **nullable**; new `notes` Text, `learning_track` String(80)
  (was `area` String(8) until migration `7d2e4f1a9c03`), `mode`
  String(16), `optional` bool default false, `priority` int default 2, `status_note` String(300),
  `moved_to_block_id` int, `actual_start` / `actual_end` UTCDateTime, `external_id` String(120) — all
  nullable except `optional`/`priority`.
- `plan_block_topics(id, block_id FK cascade, topic_id int, topic_slug String(80))`, unique
  (block_id, topic_id). The topic id is opaque (no FK crosses module boundaries); topics are never
  deleted, only archived or moved between tracks, so the link survives both.
- `plan_block_items(id, block_id FK cascade, attempt_id int)`, unique (block_id, attempt_id).
- Tutor sessions link back through `tutor_sessions.plan_block_id` (tutor module), read with
  `TutorService.sessions_for_blocks`.

### Track rule
Work-kind blocks get a `track_key` **kind first** (`_default_track`): `project` → `projects` (the
catch-all project track from `seed/tracks.yaml`; name `wifi_scanner`, `dsp_projects`, `fpga`, …
explicitly to file the time on that project); `admin` → **no track** ("Buffer", "Log & wrap" are not
study time; pass `applications` explicitly for an applications block, as the draft generator does);
`focus` / `review` / `habit` through the learning track's `plan_track_key` (`TutorService.get_track`;
the block's `learning_track`, else its first linked topic's track). An explicit `track_key` always
wins. A derived track must exist and be active, otherwise `ValueError` (422) naming the active track
keys ("track_key is required for <kind> blocks (…); active tracks: …"); an admin block without one is
simply trackless (it cannot start a
focus session but can be done, skipped or moved; `next_block` skips it). Non-work kinds must have no
track (a given one is dropped with a warning). Unknown `track_key` → `TrackNotFoundError` (404) as
before. Migration `3c7d1e5a9b42` re-filed the chat-written project/admin blocks the old area rule had
put on `leetcode`/`applications`.

### Topic track rule
Topic references (slug, name, or `track:slug`) are looked up across all learning tracks
(`TutorService.resolve_topic_slug` without a track; a bare slug that exists in several tracks is
disambiguated by the block's `learning_track`). Problems are listed separately in one `ValueError`
(422): a reference that matches nothing → "unknown topic slug(s): a, b"; an archived topic or track →
"archived topic(s): t:a; restore_topic (or restore_track) to plan them"; a topic from another track
than the block's → "topic(s) a, b (track x) don't match block track y" (one message per foreign
track; a block without `learning_track` is measured against its first topic's track). **`review`
blocks may mix tracks** (`MIXED_TRACK_KINDS`): an evening recall block legitimately spans several;
its track_key follows the block's `learning_track`, else its first topic's track. Links are stored as
`TopicRef(topic_id, track, slug)`; the day view resolves them through `mastery(include_archived=True)`
so a topic archived after it was planned still shows (flagged `archived`).

### Endpoints (additions, prefix `/api/planner`)
| Method | Path | Notes |
|---|---|---|
| GET | `/day?day_key=` | `DayPlanView`; defaults to today; **never 404**: `exists=false` with the due items in `coverage.unscheduled` when there is no plan |
| PUT | `/day` | `DayPlanSet` → `DayPlanView` (200; `warnings` filled). 409 overlap with kept blocks / stale `expected_revision` (see below); 422 validation; 404 unknown track |
| GET | `/blocks/{id}` | `DayBlockOut` (the block as `/day` lists it); 404 |
| PATCH | `/blocks/{id}` | `BlockUpdate` → `DayBlockOut`, re-read after the commit through the `/day` serializer so the two can never disagree; 409 overlap or illegal status change; 422 bad times / topic track |
| POST | `/blocks/{id}/move` | `BlockMove` → `MoveResult`; 409 block not movable / no free slot; 422 same day or bad times |
| POST | `/day/carry-over` | `CarryOverRequest` → `CarryOverResult`; 404 no source plan; 422 same day |
| GET | `/day/export?day_key=` | `list[CalendarEvent]` (the calendar-sync seam; `[]` without a plan) |

The 409 for a stale revision carries a structured detail:
`{"error": "revision_mismatch", "message": "...", "current_revision": N, "plan": <DayPlanView>}`.
Overlap conflicts: `{"error": "overlap", "message": "<lists each conflict as 'HH:MM–HH:MM title ↔
HH:MM–HH:MM title (status)'>"}`. Other 409s keep a plain string detail.

### Rules
- **set_day (`PUT /day`)** — idempotent replace. Upserts the plan row (header fields given replace
  the stored ones; `None` keeps them), then **replaces every block whose status is `planned`** and
  keeps the others (`active`, `done`, `partial`, `skipped`, `moved`). A plan that does not exist is
  created with `source` (default `chat`) and `available_minutes` from prefs. Validation (whole call
  rejected, 422): `end <= start` (same `_validate_times` rule as `save_plan`), two new blocks
  overlapping, unknown topic slug (message lists them), unknown attempt id (message lists them),
  `day_key` more than 60 days in the past, `work_window_start >= hard_stop`. **Overlap with a kept
  block that is `active`/`done`/`partial` → 409** listing the conflicts; kept `skipped`/`moved` blocks
  do not block the slot (they will not happen). Warnings (accepted, returned in `warnings`): a block
  outside `work_window_start`–`hard_stop` ("HH:MM–HH:MM <title> is outside the work window" /
  "… ends after the 20:30 hard stop"), an attempt id in more than one block, a track given on a
  non-work kind. `expected_revision` set and ≠ the plan's revision → 409 revision_mismatch **before
  anything is written**. Blocks are renumbered by start time; `revision += 1`; `PlanCreated` only
  when the row is new. Touching blocks (`id` given) is not part of this call: ids are ignored.
- **Links**: `topic_slugs` resolve through `TutorService.resolve_topic_slug(ref)` (the block's
  `learning_track` only disambiguates); `attempt_ids` through `attempts_by_ids` (all must exist).
  On `save_plan` edits, `None` keeps a block's existing links, a list replaces them.
- **day_view (`GET /day`)**: `blocks` in plan order with `topics` (name + mastery level from
  `TutorService.mastery(include_archived=True)`; an unknown id shows level 0 "Unseen"), `items`
  (`due` = `next_due <=
  day_key` and not superseded; `covered` = superseded by an attempt whose `session_id` is one of the
  block's linked tutor sessions), `tutor_sessions`, `outside_window` / `after_hard_stop`.
  `current_block_id` = the block whose [start, end) covers now (local) when `day_key` is today, else
  null (a `moved`/`skipped` block never counts). `window` = the plan's `work_window_start`/`hard_stop`
  when both set, else prefs `plan_window` (`from_plan=false`). **coverage**: due items as of the
  day (`TutorService.due_items(day_key)`, active tracks and topics only); `scheduled` = those linked
  to any block of the plan;
  `covered` = linked items re-logged as above; `unscheduled` = due items linked nowhere.
  **totals**: planned minutes of work-kind blocks not `skipped`/`moved`, by learning track and kind;
  `done_minutes` = `actual_minutes` of done + partial blocks. No plan → `exists=false`, empty
  blocks/totals, coverage still computed (everything unscheduled).
- **update_block (`PATCH /blocks/{id}`)**: only sent fields change. Times: same validation as
  save_plan plus no overlap with another live (planned/active/done/partial) block of the plan (409).
  `status`: `done`/`partial`/`skipped` from `planned`/`active`/`partial`; `planned` from
  `done`/`partial`/`skipped` (undo); an `active` block with a running focus session → 409 ("finish
  its session first"); `skipped` sets `skip_reason=other` and `skip_note=status_note`, publishes
  `BlockSkipped`; `done`/`partial` fill `actual_end` if empty (and `actual_start` if empty) and
  publish `BlockCompleted` (`actual_minutes` left as is, 0 → planned minutes is **not** assumed);
  `planned` clears `actual_*`, `status_note`, skip fields. Plan status refreshed, `revision += 1`.
  `topic_slugs` follow the topic track rule for the block's kind. The response is `DayBlockOut`: the
  block re-read through `day_view` after the commit (topics with mastery, items, tutor sessions,
  window flags), never the in-memory row — `get_block` does the same.
- **move_block (`POST /blocks/{id}/move`)**: `planned` and `partial` blocks only (409 otherwise;
  non-work kinds → 409 "breaks and meals are not carried over"). Creates a copy on `to_day_key`
  (action, kind, track, learning_track, mode, notes, optional, priority, preset, place, topics, items;
  no
  sessions, `status=planned`), creating that plan with `source=carryover` (and the source plan's
  window) when missing. Time: the given `start`/`end`, else the block's own slot if free, else the
  **first free slot of the same length** inside the target window (plan window, else prefs
  `plan_window`), 5-minute steps, not overlapping live blocks, and — when the target is today — not
  before now; none → 409 "no free slot". The original: `planned` → `moved` + `moved_to_block_id`;
  `partial` → stays `partial` (its done half counts) with `moved_to_block_id` and `status_note`
  "remainder moved to <day>"; **its copy is sized to the remainder** (planned − `actual_minutes`),
  and a partial block with less than 5 minutes left is not moved ("nothing to carry over").
  Both plans `revision += 1`.
- **carry_over (`POST /day/carry-over`)**: `move_block` for every `planned`/`partial` work-kind
  block of `from_day_key`, in plan order; blocks that cannot be placed are returned in `unmoved`
  with the reason, the rest in `moved`. 404 without a source plan; 422 when the days are equal.
- **Tutor session handlers** (`register_events`): `TutorSessionStarted` with a `plan_block_id` →
  that block `active` (from `planned`/`partial`) with `actual_start` set if empty; other statuses
  only get `actual_start`. `TutorSessionEnded` with a `plan_block_id` → if the block is `active`
  **and has no running focus session**: status = `block_status` or `done`, `actual_end` =
  `ended_at`, `actual_minutes += round(session duration)`; `skipped` as in update_block;
  `BlockCompleted` published for done/partial. Not `active` → ignored. Own session; never raise.
  The focus-session path (`start_block` / `SessionCompleted`) is unchanged.
- **next_block / `s`**: only work-kind blocks (those with a track) are candidates; a planned break
  or meal is never "the next block". `start_block` on a trackless block → 409.
- **save_plan** (the editor): unchanged semantics; accepts the new fields, derives tracks by the
  track rule, preserves links when `topic_slugs`/`attempt_ids` are null, `revision += 1`;
  `PlanSave.expected_revision` (the editor sends the plan's `revision`) → 409 `revision_mismatch`
  when stale, so an editor save never silently overwrites a chat's plan.
- **Carried-over copies are never lost.** Whenever a `planned` block is dropped — by `set_day`
  (re-planning the target day), by the editor's `save_plan`, or by `delete_plan` — and that block is
  the `moved_to_block_id` of a source block, the source gets its work back: a `moved` source becomes
  `planned` again, a `partial` source loses its link and "remainder moved" note. `set_day` reports
  this in `warnings`. `carry_over` skips blocks that already have a link, so it never duplicates.
- **completion_stats** counts work-kind blocks only (breaks/meals are not commitments) and keeps
  `moved` blocks in the denominator — they were planned for that day and not done on it — reporting
  them as `moved`. A day with 1 of 6 blocks done and 5 carried over is 1/6, not 100 %.
- **coverage never shrinks as work gets done**: a linked item that was re-logged in a linked tutor
  session is superseded and drops out of `due_items()`, so it is counted back into
  `due_items_total` and `scheduled` (and in `covered`).
- `set_day`: `summary` / `deferred_notes` given as `""` clear the stored value; `None` keeps it.
- **Plans don't change mastery**: only attempts and sessions do. Nothing here writes to tutor.
- **export_day(day_key) → list[CalendarEvent]**: one event per work-kind block (local start/end as
  aware datetimes, `uid=f"focusos-block-{id}"`). Seam for Google/iCal sync; nothing calls it yet
  except `GET /day/export`.

### Implementation notes (day plans)
- Validation order in `set_day`: revision, window, times, links (topics/attempts), overlaps among new
  blocks, overlap with kept blocks (409), and only then the track rule, so structural errors are
  reported before a missing track.
- `_reconcile` leaves an `active` block without `session_id` alone (it was activated by a tutor
  session); the old "vanished session → planned" heal only applies to blocks with a focus session.
- `moved` counts as terminal for the plan status (a plan whose blocks are all done/partial/skipped/moved
  is `closed`). `completion_stats` ignores non-work kinds; `moved` blocks count as not done (see Rules).
- A `partial` block that already has `moved_to_block_id` is not moved again (409; skipped silently by
  `carry_over`). Moves/carry-overs that create the target plan publish `PlanCreated`.
- `topic_slugs` on `BlockOut` are bare slugs (`"hashing"`); the track is on `DayBlockOut.topics`.
- Columns `plans.revision`, `plan_blocks.optional` / `priority` carry a `server_default` so the migration can
  add them as NOT NULL.
