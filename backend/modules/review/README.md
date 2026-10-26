# review

Morning plan (< 2 min) and evening shutdown (< 3 min: rate the day, one lesson, tomorrow's top 3)
in **M1**; the auto-generated weekly review with target/weight adjustment in **M3**.

Leaf module in M1: imports only `backend.core.*`.

## Data

`day_reviews` — one row per logical day (`day_key` "YYYY-MM-DD" is the primary key).

| column | type | notes |
|---|---|---|
| `morning_done_at` | UTC datetime, nullable | set by `morning_plan` |
| `top3` | JSON list of str | never NULL; pre-filled from yesterday's `top3_tomorrow` on create |
| `energy` | int 1–5, nullable | optional in the morning plan |
| `shutdown_at` | UTC datetime, nullable | set by `shutdown` |
| `rating` | int 1–5, nullable | |
| `lesson` | text, nullable | required by `shutdown`, trimmed |
| `top3_tomorrow` | JSON list of str | never NULL |
| `notes` | text, nullable | optional, trimmed; blank → NULL |
| `created_at` / `updated_at` | UTC datetime | `updated_at` refreshed on every ritual submit |

## Endpoints (prefix `/api/review`)

| method | path | body → response |
|---|---|---|
| GET | `/day?day_key=` | → `DayReviewOut` (get-or-create; `day_key` defaults to today) |
| POST | `/day/morning?day_key=` | `MorningPlanRequest` → `DayReviewOut` |
| POST | `/day/shutdown?day_key=` | `ShutdownRequest` → `DayReviewOut` |
| GET | `/recent?days=14` | → `list[DayReviewOut]` (newest first; `1 ≤ days ≤ 365`) |
| GET | `/_status` | module status (`implemented: true`) |

M3 (not mounted yet): `GET /week?week_key=` → `WeeklySummaryOut`, `POST /week/complete`.

## Rules

- **Get-or-create.** `day_review(day_key=None)` always returns a row, creating it on first read.
  A newly created row pre-fills `top3` from *yesterday's* `top3_tomorrow` when that row exists and
  has entries. The pre-fill is a draft: `morning_done_at` stays `None`, and an existing row is
  never overwritten by it.
- **List cleaning.** `top3` and `top3_tomorrow` entries are trimmed and empty entries dropped,
  order preserved. More than 3 raw entries → 422 (`max_length=3` on the request schema).
- **Morning plan** sets `top3`, `energy` (optional) and `morning_done_at = now`. Re-submitting
  *replaces* all three (an omitted `energy` clears the previous value) and refreshes the timestamp.
  Publishes `MorningPlanDone(day_key, top3: tuple)`.
- **Shutdown** sets `rating` (1–5), `lesson` (required; trimmed; whitespace-only → 422),
  `top3_tomorrow`, `notes` (optional) and `shutdown_at = now`. Re-submitting replaces.
  Order of effects: `session.commit()` → publish `DayShutdown(day_key, rating, lesson,
  top3_tomorrow: tuple)` → `backup_now()`. A backup failure is logged and never fails the request
  (on the in-memory test DB `backup_now` returns `None`).
- **Recent.** `recent(days)` returns the rows whose `day_key` lies within the last `days` days
  ending today (inclusive), newest first. Only rows that exist are returned (no gap filling).
- **Output shape.** `DayReviewOut.top3` / `top3_tomorrow` are always lists (never null);
  `energy`, `rating`, `lesson`, `notes` and the timestamps are null until set.
- **Day keys.** `day_key=None` means today (`core.clock.today_key()`, 04:00 Europe/London
  rollover). A malformed `day_key` raises `ValueError` in the service → 422 at the router.

## Events

- Publishes: `MorningPlanDone`, `DayShutdown` (M1); `WeeklyReviewCompleted` (M3).
- Consumes: none (M3 reads other modules' services at summary time).

## Testing notes

`now_utc`, `today_key` and `backup_now` are imported by name into `service.py`, so tests pin them
with `monkeypatch.setattr(backend.modules.review.service, "<name>", ...)`.

## Not yet implemented

`ReviewService.weekly_summary` and `complete_weekly` raise `NotImplementedError("...: M3")`.
