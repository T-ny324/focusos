# profile

"Know thyself": focus quality by hour × weekday, planned vs actual, estimation accuracy, procrastination
triggers, avoided tracks, **stats radar (implemented 2026-11)**, practice accuracy trends, and the
plain-English "operating manual for Tony" (rule-based; LLM-enhanced via ProfilerAgent in M4).

## Events
- Consumes: `DayShutdown` (weekly stats snapshot), `TutorSessionEnded` (tutor-session stats snapshot);
  M3 analytics will add `SessionCompleted`, `QuestionLogged`, `HabitChecked/Unchecked`, `Block*`, `PlanCreated`.
- Publishes: none.

## Rules
- Materialised analytics stats are a cache: `rebuild()` must reproduce them from source modules exactly.
- **Stat snapshots are immutable history, not cache.** No endpoint edits or deletes them and `rebuild()`
  must never touch `stat_snapshots` / `stat_snapshot_values`.
- `best_hours()` is consumed by the planner; it returns a wake-time default with `confidence=0` until there
  are enough rated sessions (≥ 20).
- Reads other modules only through their services: `tutor.service.TutorService.mastery()`,
  `practice.service.PracticeService.list_questions()`, `tracks.service.TracksService.list_items()`.

## Stats radar

A game-style radar of Tony's attributes. Attributes and their sources are configurable (Settings → Stats
attributes); scores are 0–100 and transparent (every axis carries a `basis` string and a `confidence`).

### Tables
| table | columns |
|---|---|
| `stat_attributes` | id, key (unique, `^[a-z0-9_]{1,40}$`), name, sort_order, active, created_at, updated_at |
| `stat_attribute_sources` | id, attribute_id (FK, cascade), kind (`tutor_track` / `track_practice` / `track_progress` / `self_rating`), ref, topic_prefix, exclude_prefix, window_days, weight, fallback, value, value_day, sort_order |
| `stat_snapshot_tracks` (2026-11-25) | id, snapshot_id (FK, cascade), track_id (opaque tutor track id), track_slug, track_name, status, weight, target_level, progress, mean_level, topics, topics_seen, attempts, sort_order — the ACTIVE learning tracks as they stood; `stat_snapshots.overall_progress` holds the overall figure (null on older snapshots) |
| `stat_snapshots` | id, taken_at (UTC), day_key, label, note, trigger (`manual` / `weekly` / `tutor_session`) |
| `stat_snapshot_values` | id, snapshot_id (FK, cascade), attribute_key, attribute_name, score (NULL = no data), confidence, basis, sort_order |

Each snapshot value stores the attribute **name** at the time, so history stays readable after renames
or deletions. Between 3 and 10 attributes must be active (`AttributeLimitError` → 409).

### Scoring (pure functions in `scoring.py`, unit-tested)
Each source yields `(score | None, n, confidence, basis)`:
| kind | score | n (evidence) | confidence | basis example |
|---|---|---|---|---|
| `tutor_track` (`ref` = learning-track slug, validated on create/update; optional `topic_prefix` / `exclude_prefix` on the topic *name*) | mean(level)/4 × 100 over the track's **seen** active topics (level > 0 or `last_seen` set); an archived track scores as no data (`TutorService.mastery()` only lists active tracks' active topics) | attempts on those topics (`MasteryOut.attempts`) | min(1, n/40) | `probability-quant: 5/7 topics seen, mean 2.4/4; 37 attempts` |
| `track_practice` (`ref` = track key; kind map probability→probability, brainteasers→brainteaser, leetcode→leetcode; other tracks have no questions) | solved / attempts × 100 over the last `window_days` day keys **including today** (default 90, i.e. today−89 … today; `hint` is not solved; counted with `PracticeService.outcome_counts`, never capped) | attempts | min(1, n/40) | `probability: 11/32 solved in 90 d (34%)` |
| `track_progress` (`ref` = track key) | mean `progress_pct` over the track's curriculum items (done = 100) | items | min(1, n/5) | `wifi_scanner: 2/6 items done, mean 38%` |
| `self_rating` | `value` | 0 | 0.3 fixed | `self-rated 40/100 on 2026-11-15` |

A source with no evidence (no seen topics, no questions in the window, no items, unknown track, `value`
null) has `score=None` and is **not used**. A `fallback` source is used only when no non-fallback source
has data. Attribute `score = Σ wᵢsᵢ / Σ wᵢ` and `confidence = Σ wᵢcᵢ / Σ wᵢ` over the used sources;
with none used the axis is `score=None, confidence=0, basis="no data yet"` — never 0.
`strengths` / `weaknesses` are the top / bottom 2 keys among axes with data (disjoint; with ≤ 4 scored
axes, strengths win ties for the middle).

### Snapshots and triggers
- `take_snapshot(trigger, label, note)` freezes the current `skill_radar()`; manual snapshots are unlimited.
- `auto_snapshot(trigger, day_key)` applies the rules and returns `None` when nothing is taken:
  - never a second **automatic** snapshot (weekly or tutor_session) on the same `day_key`;
  - `weekly`: on `DayShutdown`, only if no weekly snapshot exists in that ISO week
    (`core.clock.week_key_for` / `week_bounds`) → the first shutdown of each week;
  - `tutor_session`: on `TutorSessionEnded` (dated by the session's **end** time) with `attempts ≥ 1`,
    only when pref `stats_snapshot_on_tutor_session` is true (seeded `true`).
  - Consequence of the per-day rule: a tutor-session snapshot on the day of the week's first shutdown
    stands in for that week's weekly snapshot (the weekly one is not deferred to another day).
- Handlers (`events.py`) open their own session via `core.db.session_factory()` and never raise.

### Endpoints (`/api/profile`)
| method | path | body → response |
|---|---|---|
| GET | `/stats/current` | → `StatsRadar` |
| GET | `/stats/attributes?include_inactive=` | → `[StatAttributeOut]` |
| POST | `/stats/attributes` | `StatAttributeCreate` → 201 `StatAttributeOut` (409 duplicate key / limit) |
| GET | `/stats/attributes/{key}` | → `StatAttributeOut` |
| PUT | `/stats/attributes/{key}` | `StatAttributeUpdate` (full replace) → `StatAttributeOut` (409 limit) |
| DELETE | `/stats/attributes/{key}` | → 204 (409 limit) |
| GET | `/stats/snapshots?limit=` | → `[SnapshotSummary]` newest first |
| POST | `/stats/snapshots` | `SnapshotCreate` → 201 `SnapshotOut` (trigger `manual`) |
| GET | `/stats/snapshots/{id}` | → `SnapshotOut` |
| GET | `/stats/history?attribute_key=` | → `StatHistory`; each point carries `attribute_name` as stored in that snapshot (404 if the key has neither an attribute nor history) |
Errors: `LookupError` → 404, `AttributeExistsError` / `AttributeLimitError` → 409, other `ValueError` → 422
(e.g. `tutor_track` with a `ref` that names no learning track, a track source without `ref`).
Snapshots also freeze the per-track progress (`take_snapshot` → `TutorService.progress(include_archived=False)`) and
`GET /stats/track-history?track=<slug>` (`track_history`) walks it like `history` walks an attribute.

### Seed
`seed/stats.yaml` (`seed_key="stats"`, section `{attributes: [...]}`) is inserted **only when
`stat_attributes` is empty**, so re-seeding never undoes edits or deletions.
