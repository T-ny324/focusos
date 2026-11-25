# tutor

Backing store for an external Claude tutor (via a local MCP server calling this REST API): learning
tracks and their topics, practice sessions, attempts, spaced review, per-topic mastery and per-track
progress, error-tag statistics and habit notes. Consumer of `practice` (attempts on practice-kind
tracks are mirrored as practice questions) and `tracks` (`plan_track_key` must be a priority track).

## Public interface
`service.TutorService(session)` and `schemas.*` (enums in `enums.py`, re-exported from `schemas`).
Errors: `TopicNotFoundError`, `TrackNotFoundError`, `SessionNotFoundError`, `AttemptNotFoundError` (all
`LookupError`, 404), `SessionStateError` (ended session / another open one, 409) and its subclass
`TopicArchivedError` (attempt on an archived topic/track; the message names the restore call),
`TopicExistsError` / `TrackExistsError` (`ValueError`, 409). Other `ValueError` -> 422. Imports other
modules only via `practice.service` / `practice.schemas` / `tracks.service`.
`seed(session, data)`: `data["tracks"]` = `[{name, description?, plan_track_key?, weight?, target_level?,
topics: [name, …]}]`; inserts missing tracks (by slug) and topics (by slug within the track), never
changes existing rows; a legacy `data["topics"]` = `[{area, name}]` list is mapped through `legacy.classify`.

## Learning tracks (2026-11-25)
- A **track** (`tutor_tracks`) is a named, weighted group of topics: `slug` (unique, from the name, never
  changes), `status` active | archived, `weight` (share of the overall progress, default 1.0),
  `target_level` (the level that counts as 100 % for a topic, default 4), `plan_track_key` (the priority
  track from the `tracks` module that day plans and the practice mirror file this work under; null =
  plans need an explicit `track_key`), `sort_order`, `description`, `colour`, `icon`, `archived_at`.
- Every topic belongs to exactly one track (`track_id`); `active = false` + `archived_at` = archived.
  Topics move between tracks (`move_topic`: mastery and attempts travel with them; 409 on a slug clash).
- **Archiving never deletes**: attempts, sessions, mastery and snapshots stay. An archived track or
  topic is simply out of scope: `mastery()`, `due_items()`, `error_tag_counts()`, `progress()` and
  the planner's topic links cover active topics of active tracks unless `include_archived=True`;
  `log_attempt` on one raises `TopicArchivedError` (409: "… call restore_topic(…)").
- **Progress** (`progress.py`, pure): a topic contributes `min(1, level / target_level)`; a track is the
  mean of its active topics' contributions × 100 (`None` with no active topics: excluded, never 0 %);
  `overall` is the weight-weighted mean of the active tracks with a value. Archived tracks are listed
  with `include_archived` (frozen levels) and never count towards `overall`.
- **Topic references** (`resolve_topic`): name or slug, optionally `track:slug` / `track/slug`
  (`track` = slug or name). Active topics of active tracks win over archived ones; a reference still
  matching topics in several tracks raises `ValueError` listing `track:slug` options.
- **Practice mirror** follows the track's `plan_track_key`: probability → probability questions,
  brainteasers → brainteasers, leetcode → leetcode; any other key (ml_pipelines, agentic_ai, …) or none
  → no mirror (`question_id` null). Question topics are `[track.slug, topic.slug]`.
- Migration `7d2e4f1a9c03` created the tracks from the old areas and name prefixes (`legacy.py`).

## Vocabulary
- `TrackStatus`: active, archived. `TutorResult`: correct, right_idea_flawed, wrong, correct_too_slow.
- `TutorErrorTag`: SETUP, CONDITIONING, OVERCOUNT, ALGEBRA, APPROX, PATTERN-MISS, DP-STATE, EDGE, COMPLEXITY,
  SPEED, COMMS. `TutorSessionMode`: drill_prob, drill_code, drill_mix, learn, mock, review, explain, diagnostic.
- Mastery level 0-4 (`MASTERY_LABELS`: Unseen, Exposed, Assisted, Independent, Interview-ready); hint rung 0-4.
- Inputs are case-insensitive (`"Correct"`, `"setup"`, track names); stored/returned canonical. Invalid
  values give a 422 whose message lists the valid values.

## Tables
`tutor_tracks` (slug unique), `tutor_topics` (track_id+slug unique), `tutor_sessions` (summary JSON,
`imported`), `tutor_attempts` (`interval_days`, `next_due`, `superseded_by`, `question_id`, self FK
`is_variant_of` SET NULL),
`tutor_mastery` (one row per topic, unique), `tutor_habit_notes`. Day keys use the 04:00 Europe/London rollover.
All datetimes in responses are Europe/London-aware (`+00:00` / `+01:00`).

## Endpoints (prefix `/api/tutor`)
| Method | Path | Body / query -> response |
|---|---|---|
| GET | `/tracks?include_archived=` | `list[TrackOut]` (active first, sort order) |
| POST | `/tracks` | `TrackCreate` -> `TrackOut` 201; 409 duplicate slug; 422 unknown `plan_track_key` |
| GET / PATCH | `/tracks/{ref}` | `ref` = slug or name; PATCH `TrackUpdate` (only sent fields; `plan_track_key: null` clears) |
| POST | `/tracks/{ref}/archive` · `/restore` | `TrackOut` (idempotent) |
| GET | `/progress?include_archived=` | `ProgressOut` `{overall, tracks: [{slug, progress, mean_level, topics, topics_seen, attempts, topic_levels}]}` |
| GET | `/topics?track=&include_archived=` | `list[TopicOut]` (`track` = slug or name) |
| POST | `/topics` | `{track, name}` -> `TopicOut` 201; 404 unknown track; 409 duplicate slug in the track |
| PATCH | `/topics/{ref}` | `ref` = id, name, slug or `track:slug`; `{name?, active?, sort_order?}` -> `TopicOut`; 404 |
| POST | `/topics/{ref}/move` | `{track}` -> `TopicOut`; 409 slug clash in the target |
| POST | `/topics/{ref}/archive` · `/restore` | `TopicOut` |
| POST | `/sessions` | `{mode, goal, plan_block_id?}` -> `SessionOut` 201; 409 if one is open |
| GET | `/sessions?n=5` | `list[SessionOut]`, newest first |
| GET | `/sessions/{id}` | `SessionOut`; 404 |
| POST | `/sessions/{id}/end` | `{gains?, habits_observed?, next_session_plan=[], block_status?}` -> `SessionOut`; 409 ended |
| DELETE | `/sessions/{id}` | 204; 404 unknown; **409 when the session has attempts** (only empty "planning only" sessions can go) or when it is still open and linked to a planner block (end it first so the block is closed) |
| POST | `/attempts` | `AttemptCreate` -> `AttemptOut` 201; 409 archived topic/track |
| GET | `/attempts/due?as_of=&include_archived=` | `list[DueItemOut]` |
| GET | `/mastery?include_archived=` | `list[MasteryOut]` (active topics of active tracks by default) |
| PUT | `/mastery` | `{topic, level, notes?, track?}` -> `MasteryOut` |
| GET | `/error-tags?since=&last_n_sessions=&include_archived=` | `ErrorTagCounts` `{counts, attempts_considered, sessions_considered}` |
| GET / POST | `/habit-notes` | `list[HabitNoteOut]` / `{text}` -> 201 |
| POST | `/import` | `SessionImport` -> `SessionOut` 201 |

`AttemptCreate`: `session_id?, topic (name, slug or track:slug), track?, item, is_variant_of?, result,
hint_rung=0, time_seconds?, target_seconds (required, >=1), error_tags=[], notes?`. Day-key params must
match `YYYY-MM-DD` and be a real date (422).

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
- **Practice mirror**: an attempt on a track whose `plan_track_key` is probability / brainteasers /
  leetcode logs a practice question of that kind (source "Claude tutor"; correct/too_slow -> solved,
  right_idea_flawed -> hint, wrong -> failed; topics `[track.slug, topic.slug]`; difficulty 3) with
  `auto_enqueue=False`, so practice creates no review item; this module owns the schedule. Other tracks
  are not mirrored. One commit covers attempt, supersede, mastery and the question.
- **Mastery**: an attempt sets `last_seen`, raises level 0 -> 1 (never lowers, never raises beyond 1), and sets
  `next_due` to the minimum `next_due` of the topic's unsuperseded attempts. `PUT /mastery` sets the level and
  keeps notes when `notes` is null. `GET /mastery` has one row per active topic (level 0 and nulls with no row).
- **Topics**: slug = lower-case, non-alphanumerics -> `-`; `sort_order` = max + 1 in the track. Lookup is
  case-insensitive on name or slug across tracks (see "Topic references" above).
- **Session summary** (on end; stored in `summary`): `attempts`, `by_result` (all results), `score` = mean of
  weights correct 1 / too_slow 0.75 / right_idea_flawed 0.5 / wrong 0 (2 dp, null when empty), `avg_hint_rung`
  (2 dp), `pct_on_target` (among timed attempts, integer, null if none), `error_tag_counts` (all tags),
  `topics` `[{track, topic, attempts}]` (`area` in summaries written before 2026-11-25), `duration_minutes`.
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
  `session_id` tell whether a scheduled item was re-logged), `resolve_topic_slug(ref, track=None)`
  (`"hashing"`, `"leetcode-neetcode-150:hashing"`, or a name; a bare slug present in several tracks →
  `ValueError` naming them; unknown → `TopicNotFoundError`), `topics_by_ids(ids)`, `get_track(ref)`
  (its `plan_track_key` picks the planner's `track_key`), `delete_session(id)`.

## Events
Publishes `TutorSessionStarted(session_id, day_key, plan_block_id)` after `start_session` and
`TutorSessionEnded(session_id, day_key, attempts, plan_block_id, block_status, ended_at)` after
`end_session` (`day_key` = the END day; not published for imports). Consumes none. Practice publishes
`QuestionLogged` for mirrored attempts.

## Tests
`uv run pytest backend/modules/tutor -q` (`freeze` patches `service.now_utc`).
