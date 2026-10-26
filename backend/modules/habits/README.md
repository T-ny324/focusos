# habits

Daily/weekly habits, check-offs, streaks, the "never miss twice" rule, and per-habit heatmaps.

## Public interface
- `service.HabitsService(session)` — see method docstrings in `service.py`.
- `schemas.*` — request/response models.
- Seed section: `habits.items[]` in `seed/habits.yaml` (matched by `name`, never overwritten).

## Endpoints (prefix `/api/habits`)
| Method | Path | Milestone |
|---|---|---|
| GET | `` | M0 (list) |
| POST | `` | M1 |
| PATCH / DELETE | `/{id}` | M1 (delete = archive) |
| GET | `/today?day_key=` | M1 |
| POST / DELETE | `/{id}/check` | M1 |
| GET | `/streaks` | M1 |
| GET | `/{id}/heatmap?weeks=26` | M1 |

## Events
- Publishes: `HabitChecked`, `HabitUnchecked`.
- Consumes: none.

## Rules
- Never-miss-twice: a single missed day is fine; flag when yesterday was missed and today is still unchecked.
- Streak for daily habits counts consecutive logical days (04:00 rollover) up to and including today-or-yesterday.
