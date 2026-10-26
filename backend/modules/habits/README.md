# habits

Daily/weekly habits, check-offs, streaks, the "never miss twice" rule, and per-habit heatmaps.
Leaf module: imports only `backend.core.*`. Status: **M1 implemented**.

## Public interface
- `service.HabitsService(session)` — `list_habits`, `create`, `get`, `update`, `archive`, `check`,
  `uncheck`, `today`, `streaks`, `heatmap`, `never_miss_twice_flags`, `checked_count`.
  Unknown ids raise `service.HabitNotFoundError`; a duplicate name raises `service.HabitConflictError`;
  a malformed `day_key` raises `ValueError`.
- `schemas.*` — request/response models (`HabitCreate/Update/Out`, `HabitsToday`, `HabitTodayItem`,
  `StreakInfo`, `HabitHeatmap`, `CheckRequest`).
- Seed section: `habits.items[]` in `seed/habits.yaml` (matched by `name`, never overwritten).

## Endpoints (prefix `/api/habits`)
| Method | Path | Returns | Notes |
|---|---|---|---|
| GET | `?include_inactive=` | `list[HabitOut]` | ordered by `sort_order`, `id`; archived hidden by default |
| POST | `` | 201 `HabitOut` | 409 on a duplicate name |
| PATCH | `/{id}` | `HabitOut` | partial update; `active=false/true` sets/clears `archived_at` |
| DELETE | `/{id}` | 204 | archive (soft delete): `active=False`, `archived_at=now`; checks kept; idempotent |
| GET | `/today?day_key=` | `HabitsToday` | active habits with checked/streak/flags for the day (default today) |
| POST | `/{id}/check` | `HabitTodayItem` | body `CheckRequest` optional, `day_key` defaults to today; idempotent |
| DELETE | `/{id}/check?day_key=` | `HabitTodayItem` | 200 no-op when the day was not checked |
| GET | `/streaks` | `list[StreakInfo]` | active habits only |
| GET | `/{id}/heatmap?weeks=26` | `HabitHeatmap` | `weeks` 1..104 |

Errors: unknown id → 404; duplicate name → 409; invalid payload / `weeks` / `day_key` → 422.

## Events
- Publishes (after commit, only when a row was actually inserted/removed): `HabitChecked`,
  `HabitUnchecked` — both carry `habit_id` and `day_key`.
- Consumes: none.

## Rules
Day keys follow the 04:00 rollover (`core.clock`). Weeks are ISO weeks, Mon–Sun.

**True daily habit** — `cadence=daily` and `target_per_week=7`:
- `current_streak` = consecutive logical days ending today if today is checked, otherwise ending
  yesterday. An unchecked *today* never breaks the streak; two unchecked days reset it to 0.
- `longest_streak` = longest run of consecutive checked days ever.
- `missed_yesterday` = the habit already existed yesterday (`created_at`'s day ≤ yesterday) and
  yesterday is unchecked.
- `never_miss_twice_warning` = `missed_yesterday` and today still unchecked. Checking today clears
  the warning (`missed_yesterday` stays true for the day).

**Every other habit** — `cadence=weekly`, or daily with `target_per_week < 7` (e.g. Exercise 5/week):
- `current_streak` = consecutive ISO weeks that met `target_per_week`, counting the current week as
  soon as it is met; an open, not-yet-met current week does not break the streak.
- `longest_streak` = longest run of consecutive weeks that met the target.
- `missed_yesterday` = always false.
- `never_miss_twice_warning` = today unchecked **and** `target_per_week − checks_this_week` is
  greater than the days remaining in the week including today (the target can no longer be hit
  unless every remaining day is checked).

**Other**
- `StreakInfo.checks_this_week` counts checks in the current ISO week; `last_checked_day` is the
  latest checked day (any week) or null.
- `HabitsToday.items` are the active habits ordered by `sort_order`, `id`; `checked`/`total` are the
  counts for that day.
- `heatmap(id, weeks)` returns one cell per day from the Monday `(weeks − 1)` weeks ago through
  today. `completion_rate` = checks ÷ days in that range on or after the habit's creation day
  (0.0 when there are none); checks before the creation day show as cells but don't count.
- `checked_count(day_key)` → `(checked among active habits, active total)` for planner MVD/profile.
- `never_miss_twice_flags(day_key)` → ids of active habits whose warning is on.

## Tests
`uv run pytest backend/modules/habits -q` — service tests on the bare `db` fixture (time frozen via
the module-local `freeze` fixture, which monkeypatches `service.now_utc` / `service.today_key`) and
endpoint tests through `client` (seeded with the 5 baseline habits).
