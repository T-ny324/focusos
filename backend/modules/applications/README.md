# applications

Lightweight job pipeline: company, role, stage, next action, deadline. Enough to make "send 2 applications"
a trackable daily item. Not a CRM. Leaf module: imports only `backend.core.*`. Status: **M2 implemented**.

## Public interface
- `service.ApplicationsService(session)` — `list_applications`, `create`, `get`, `update`, `delete`,
  `summary`, `sent_count`, `deadlines`, `unsent_deadlines`. Unknown ids raise `service.ApplicationNotFoundError`; blank
  company/role, over-long fields or a malformed `day_key` raise `ValueError`.
- `schemas.*` — `ApplicationCreate/Update/Out`, `PipelineSummary`, `DAY_KEY_PATTERN`.
- Table `applications` (`models.Application`): id, company(120), role(160), role_type, stage (indexed),
  next_action(300)?, deadline (Date, indexed)?, url(500)?, priority (1 top .. 3, default 2), notes?,
  applied_day (`String(10)`)?, created_at, updated_at.

## Endpoints (prefix `/api/applications`)
| Method | Path | Returns | Notes |
|---|---|---|---|
| GET | `?stage=&active_only=` | `list[ApplicationOut]` | `active_only` defaults true; bad stage → 422 |
| POST | `` | 201 `ApplicationOut` | blank company/role → 422 |
| GET | `/{id}` | `ApplicationOut` | 404 |
| PATCH | `/{id}` | `ApplicationOut` | partial; 404; blank company/role → 422 |
| DELETE | `/{id}` | 204 | hard delete; 404 |
| GET | `/summary?day_key=` | `PipelineSummary` | malformed day key → 422 |
| GET | `/deadlines?days=` | `list[ApplicationOut]` | `days` 0..365, default 7 |

## Events
- Publishes (after commit): `ApplicationUpdated(application_id, stage, newly_applied, day_key)`.
  - On create: always, `newly_applied` = initial stage is a sent stage and `applied_day == today` (a backfilled application is not "applied today").
  - On update: with `newly_applied=True` when the stage moves to a sent stage and `applied_day` was
    unset; otherwise with `newly_applied=False` only when the stage actually changed.
- Consumes: none.

## Rules
- **Active** = stage not in {rejected, withdrawn}. **Sent** = applied, online_test, interview, final, offer.
- **Ordering** (list, next_actions): `priority` asc, `deadline` asc with NULLs last, `updated_at` desc.
- **applied_day on create**: `ApplicationCreate.applied_day` (optional day key) is used when the initial stage is a sent stage (backfill); default today; ignored for unsent stages.
- **applied_day** is stamped with `today_key()` the first time a row is in a sent stage (on create or
  update) and never changes afterwards, even if the stage moves back. Hence `newly_applied` fires once.
- **Update** is partial: `null`/omitted = unchanged. To clear `next_action`, `deadline`, `url` or `notes`
  send `""` (stored as NULL; whitespace-only strings also clear). `company`/`role` may not become blank.
  Strings are stripped. Every update bumps `updated_at`.
- **summary(day_key=today)**: `by_stage` has every stage (0 if empty, all rows incl. inactive);
  `applied_today` = rows with `applied_day == day_key`; `applied_this_week` = `applied_day` within the ISO
  week (Mon–Sun) of `day_key`; `due_soon` = active, not-yet-sent rows with a deadline ≤ `day_key`+7 days
  (overdue included), soonest first; `next_actions` = active rows with a non-empty `next_action`, list
  order, max 10.
- **sent_count(day_key)** = `applied_today` for that day (planner's "send N applications" item).
- **deadlines(days=7)**: active rows with `deadline <= today + days` (overdue included, sent stages
  included), soonest first; `days` floors at 0.
- **unsent_deadlines(from_day, days=7)**: active, not-yet-sent rows with `deadline <= from_day + days` (overdue included), soonest first. Used by the planner's admin block.

## Tests
`uv run pytest backend/modules/applications -q` — service tests on the bare `db` fixture with the clock
frozen via the autouse `freeze`/`today` fixtures (monkeypatch `service.now_utc` / `service.today_key`,
default 2026-10-28), event assertions via `backend.core.events.bus`, and endpoint tests through `client`.
