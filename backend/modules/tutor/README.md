# tutor

Backing store for an external Claude tutor (via a local MCP server calling this REST API): quant-interview
practice sessions, attempts, spaced review, per-topic mastery, error-tag statistics and habit notes.
Consumer of `practice`: each attempt is mirrored as a practice question.

## Public interface
`service.TutorService(session)` and `schemas.*` (enums in `enums.py`, re-exported from `schemas`).
Errors: `TopicNotFoundError`, `SessionNotFoundError`, `AttemptNotFoundError` (all `LookupError`, 404),
`SessionStateError` (ended session / another open one, 409), `TopicExistsError` (`ValueError`, 409).
Other `ValueError` -> 422. Imports other modules only via `practice.service` / `practice.schemas`.
`seed(session, data)`: `data["topics"]` = `[{area, name}]`, inserts the missing ones, returns the count.

## Vocabulary
- `TutorArea`: Prob, Stats, Fin, Code. `TutorResult`: correct, right_idea_flawed, wrong, correct_too_slow.
- `TutorErrorTag`: SETUP, CONDITIONING, OVERCOUNT, ALGEBRA, APPROX, PATTERN-MISS, DP-STATE, EDGE, COMPLEXITY,
  SPEED, COMMS. `TutorSessionMode`: drill_prob, drill_code, drill_mix, learn, mock, review, explain, diagnostic.
- Mastery level 0-4 (`MASTERY_LABELS`: Unseen, Exposed, Assisted, Independent, Interview-ready); hint rung 0-4.
- Inputs are case-insensitive (`"prob"`, `"Correct"`, `"setup"`); stored/returned canonical. Invalid values give
  a 422 whose message lists the valid values.

## Tables
`tutor_topics` (area+slug unique), `tutor_sessions` (summary JSON, `imported`), `tutor_attempts` (denormalised
`area`, `interval_days`, `next_due`, `superseded_by`, `question_id`, self FK `is_variant_of` SET NULL),
`tutor_mastery` (one row per topic, unique), `tutor_habit_notes`. Day keys use the 04:00 Europe/London rollover.
All datetimes in responses are Europe/London-aware (`+00:00` / `+01:00`).

## Endpoints (prefix `/api/tutor`)
| Method | Path | Body / query -> response |
|---|---|---|
| GET | `/topics?area=&include_inactive=` | `list[TopicOut]` |
| POST | `/topics` | `{area, name}` -> `TopicOut` 201; 409 duplicate slug |
| PATCH | `/topics/{id}` | `{name?, active?, sort_order?}` -> `TopicOut`; 404 |
| POST | `/sessions` | `{mode, goal, plan_block_id?}` -> `SessionOut` 201; 409 if one is open |
| GET | `/sessions?n=5` | `list[SessionOut]`, newest first |
| GET | `/sessions/{id}` | `SessionOut`; 404 |
| POST | `/sessions/{id}/end` | `{gains?, habits_observed?, next_session_plan=[], block_status?}` -> `SessionOut`; 409 ended |
| DELETE | `/sessions/{id}` | 204; 404 unknown; **409 when the session has attempts** (only empty "planning only" sessions can go) or when it is still open and linked to a planner block (end it first so the block is closed) |
| POST | `/attempts` | `AttemptCreate` -> `AttemptOut` 201 |
| GET | `/attempts/due?as_of=` | `list[DueItemOut]` |
| GET | `/mastery` | `list[MasteryOut]` (active topics) |
| PUT | `/mastery` | `{area, topic, level, notes?}` -> `MasteryOut` |
| GET | `/error-tags?since=&last_n_sessions=` | `ErrorTagCounts` `{counts, attempts_considered, sessions_considered}` |
| GET / POST | `/habit-notes` | `list[HabitNoteOut]` / `{text}` -> 201 |
| POST | `/import` | `SessionImport` -> `SessionOut` 201 |

`AttemptCreate`: `session_id, area, topic (name or slug), item, is_variant_of?, result, hint_rung=0,
time_seconds?, target_seconds (required, >=1), error_tags=[], notes?`. Day-key params must match
`YYYY-MM-DD` and be a real date (422).

## Rules
- **One open session**: `start_session` fails (409) while any session has `ended_at IS NULL`.
  Attempts can only be logged to an open session. Imports are historical: allowed while a session is open
  and never touch it.
- **Review rule** (first match wins) gives `interval_days`; `next_due = day_key + interval_days`:
  1. `wrong`, or hint rung 4 -> 0
  2. `right_idea_flawed`, or rung 2-3 -> 2
  3. `correct`, rung 0, timed within target, and `is_variant_of` set -> 14, or 30 if the parent's interval >= 14
  4. `correct`, rung 0 -> 5
  5. otherwise (correct with rung 1, `correct_too_slow`) -> 3 (our addition)
- **Supersede**: the parent (`is_variant_of`) and any earlier unsuperseded attempt in the same topic with the
  same item text (case-insensitive, stripped) get `superseded_by = new id`. Only unsuperseded attempts are due.
- **Practice mirror**: each attempt logs a practice question (source "Claude tutor", kind Prob/Stats ->
  probability, Fin -> brainteaser, Code -> leetcode; correct/too_slow -> solved, right_idea_flawed -> hint,
  wrong -> failed; topics `[area.lower(), topic.slug]`; difficulty 3) with `auto_enqueue=False`, so practice
  creates no review item; this module owns the schedule. `log_question` commits, which also commits the
  attempt, supersede and mastery rows written before it; `question_id` is then set in a second commit.
- **Mastery**: an attempt sets `last_seen`, raises level 0 -> 1 (never lowers, never raises beyond 1), and sets
  `next_due` to the minimum `next_due` of the topic's unsuperseded attempts. `PUT /mastery` sets the level and
  keeps notes when `notes` is null. `GET /mastery` has one row per active topic (level 0 and nulls with no row).
- **Topics**: slug = lower-case, non-alphanumerics -> `-`; `sort_order` = max + 1 in the area. Lookup is
  case-insensitive on name or slug among active topics (an inactive exact match is also accepted).
- **Session summary** (on end; stored in `summary`): `attempts`, `by_result` (all results), `score` = mean of
  weights correct 1 / too_slow 0.75 / right_idea_flawed 0.5 / wrong 0 (2 dp, null when empty), `avg_hint_rung`
  (2 dp), `pct_on_target` (among timed attempts, integer, null if none), `error_tag_counts` (all tags),
  `topics` `[{area, topic, attempts}]`, `duration_minutes`.
- **Error tags**: `since` (day key) and `last_n_sessions` (newest by `started_at`, open included) combine with AND.
- **Import**: creates an ended session (`imported=true`), attempts at `attempted_at` or `started_at + i min`,
  validated (topics, variants) before anything is written.

## Planner links (2026-11)
- `tutor_sessions.plan_block_id` (opaque int, nullable, indexed) is the planner block a session was
  started for — the same pattern as `focus_sessions.plan_block_id`. A session belongs to at most one
  block by construction; a block may have several sessions. The id is **not validated here** (no
  cross-module FK): the MCP tool checks the block exists before starting.
- `SessionEnd.block_status` (`done` | `partial` | `skipped`, optional) says how the planner should close
  the linked block; it is only carried on the event, nothing is stored here.
- `next_session_plan` is for *tutoring notes for the next session*. Day plans live in the planner
  (`PUT /api/planner/day`, MCP `set_day_plan`); never create a session just to store a plan.
- Helpers for the planner: `sessions_for_blocks(block_ids) -> dict[block_id, list[SessionOut]]`,
  `attempts_by_ids(ids) -> list[AttemptOut]` (missing ids absent; `superseded_by` + the superseder's
  `session_id` tell whether a scheduled item was re-logged), `resolve_topic_slug(ref, area=None)`
  (`"hashing"`, `"Code:hashing"`, `"Code/hashing"`, or a name; a bare slug present in several areas →
  `ValueError` naming them; unknown → `TopicNotFoundError`), `delete_session(id)`.

## Events
Publishes `TutorSessionStarted(session_id, day_key, plan_block_id)` after `start_session` and
`TutorSessionEnded(session_id, day_key, attempts, plan_block_id, block_status, ended_at)` after
`end_session` (`day_key` = the END day; not published for imports). Consumes none. Practice publishes
`QuestionLogged` for mirrored attempts.

## Tests
`uv run pytest backend/modules/tutor -q` (`freeze` patches `service.now_utc`).
