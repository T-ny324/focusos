# tracks

Priority tracks (Tier 1–3 with weights and weekly targets), curricula (ordered milestones/lessons/modules per
track — the TradingInterview module tracker is curriculum items with `kind=module` on the `tradinginterview`
track), and engineering projects with work logs (M2).

## Public interface
- `service.TracksService(session)`; errors `service.TrackNotFoundError`, `service.TrackAlreadyExistsError`,
  `service.CurriculumItemNotFoundError`, `service.ProjectNotFoundError`.
- `schemas.*` (`TrackCreate/Update/Out`, `CurriculumItemCreate/Update/Out`, `CurriculumProgress`,
  `TrackProgress`; `ProjectCreate/Update/Out`, `ProjectLogCreate/Out`); `service.ProjectLogEntryNotFoundError` (entry missing or
  belonging to another project; router -> 404). `ProjectLogCreate.minutes` is 0-1440.
- Seed: `tracks.items[]` in `seed/tracks.yaml` (matched by `key`). No curriculum items are seeded — Tony adds
  course modules in the UI.

## Tables
- `tracks` (M0).
- `curriculum_items` (M1): `track_key` FK → `tracks.key` (cascade), `title`, `kind`, `order`, `est_minutes`,
  `url`, `notes`, `status`, `progress_pct`, `time_spent_minutes`, `completed_at`, `created_at`, `updated_at`.
- `curriculum_progress_log` (M1): one row per `set_progress` call — `item_id` FK (cascade), `day_key`,
  `minutes_added`, `pct_after`, `note`, `created_at`. This is what weekly minutes and history are read from.
- `projects` (M2): `track_key` FK (cascade), `name`, `goal`, `next_action`, `blockers`, `status`
  (active/paused/done), `created_at`, `updated_at`.
- `project_log` (M2): `project_id` FK (cascade), `text`, `minutes`, `day_key` (indexed), `created_at`.

## Endpoints (prefix `/api/tracks`)
| Method | Path | Milestone | Notes |
|---|---|---|---|
| GET | `` | M0 | `?include_inactive=` |
| PATCH | `/{key}` | M0 | weight, target, url, preset, active… · 404 |
| POST | `` | M1 | `TrackCreate` → 201 · 409 on duplicate key |
| GET | `/items?track_key=` | M1 | ordered by `track_key, order, id` · 404 unknown track |
| POST | `/items` | M1 | `CurriculumItemCreate` → 201 · 404 unknown track |
| PATCH | `/items/{id}` | M1 | `CurriculumItemUpdate` partial · 404 |
| DELETE | `/items/{id}` | M1 | 204 (log rows cascade) · 404 |
| POST | `/items/{id}/progress` | M1 | `CurriculumProgress` → `CurriculumItemOut` · 404 |
| GET | `/progress` | M1 | `list[TrackProgress]`, one per active track in seeded order |
| GET | `/projects?track_key=&include_done=` | M2 | `list[ProjectOut]` · 404 unknown track |
| POST | `/projects` | M2 | `ProjectCreate` → 201 · 404 unknown track · 422 blank name/goal |
| GET | `/projects/{id}` | M2 | 404 |
| PATCH | `/projects/{id}` | M2 | partial · 404 · 422 blank name/goal |
| DELETE | `/projects/{id}` | M2 | 204 (entries cascade) · 404 |
| POST | `/projects/{id}/log` | M2 | `ProjectLogCreate` → 201 · 404 · 409 project is done |
| GET | `/projects/{id}/log?limit=` | M2 | newest first (default 50) · 404 |
| DELETE | `/projects/{id}/log/{entry_id}` | M2 | 204 · 404 unknown project, unknown entry, or entry of another project |

## Rules
- `set_progress(item_id, CurriculumProgress)`: `progress_pct` **replaces** the current value; `minutes_added`
  accumulates into `time_spent_minutes`; every call writes one `curriculum_progress_log` row
  (`day_key = today_key()`, `pct_after`, `note`). If `notes` is non-blank it is appended to `item.notes` as a
  line `[YYYY-MM-DD] <notes>` (created if empty). Status: `100` → `done` and `completed_at` set **once** (a
  repeat 100 keeps the original stamp); `1–99` → `in_progress` (clears `completed_at`); `0` leaves the status
  alone unless the item was `done`, which drops back to `todo`. `updated_at` always bumps.
- `update_item`: partial update. `status=done` stamps `completed_at` (if unset) and lifts `progress_pct` to
  100 if lower; `status=todo|in_progress` clears `completed_at` (pct untouched). No event.
- `progress_summary`: per active track — `items_total`, `items_done`, `pct = done/total` (0.0 with no items),
  `minutes_this_week` = sum of curriculum log minutes **plus project log minutes** whose `day_key` falls in the current
  ISO week (`week_bounds(week_key_for(today_key()))`), `weekly_target_minutes` from the track.
- `list_projects`: ordered active, paused, done then `updated_at` desc; done hidden unless
  `include_done`; unknown `track_key` → `TrackNotFoundError`. `total_minutes` / `last_entry_at` come from one
  aggregate join (no N+1).
- `create_project` / `update_project`: strings are stripped; a blank `name` or `goal` -> `ValueError` (422) on
  both. `next_action` / `blockers`: on create a blank value is stored as `null`; on update `""` means
  "clear to `null`" (stored and returned as `null`; omitted/`null` leaves the field alone) — same convention as the
  applications module. Update only changes non-None fields and bumps `updated_at`. `delete_project` cascades
  entries. Unknown id -> `ProjectNotFoundError`.
- `delete_entry(project_id, entry_id)`: removes one entry; an unknown entry or one belonging to a different
  project raises `ProjectLogEntryNotFoundError` (404). Does not touch `updated_at`; `total_minutes` and
  `minutes_this_week` are computed on read so they drop immediately. No event.
- `log_entry`: `day_key = today_key()`, bumps project `updated_at`; a `done` project raises
  `ValueError("project is done")` (API: 409). `list_entries(project_id, limit=50)` newest first.
- `minutes_on_day(track_key, day_key)`: curriculum + project log minutes for that day.
- `now_utc` and `today_key` are imported by name into `service.py` so tests can monkeypatch them.

## Events
- Publishes: `CurriculumItemUpdated(item_id, track_key, progress_pct, minutes_added, completed, day_key)`
  from `set_progress`, after commit.
  `ProjectLogged(project_id, track_key, minutes, day_key)` from `log_entry`, after commit.
- Consumes: none (leaf module).

## Notes
- `track.key` is the foreign identity used by every other module (as a plain string, no FK across modules).
- No scraping of TradingInterview: progress is logged manually; `url` is an outbound link only. Nothing in
  the backend is TradingInterview-specific beyond `kind=module`.
