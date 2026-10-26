# planner

The day as time blocks. Each block is an implementation intention ("At 09:00 I will finish Q1–Q5 of
TradingInterview probability set 3 at my desk"). Manual editor in M1; rule-based draft generation in M2;
PlannerAgent proposals in M4 land here via `save_plan(source=AGENT)`.

## Anti-procrastination hooks owned here
- `start_block` — the single "Start next block" button (< 5 s).
- `skip_block` — requires a reason (tired / avoided / unclear / interrupted / other).
- `smallest_next_action` — the 2-minute version, started as a 5-minute block.
- `mvd_status` — minimum viable day, from prefs.

## Events
- Publishes: `PlanCreated`, `BlockStarted`, `BlockCompleted`, `BlockSkipped`.
- Consumes: `SessionCompleted` (marks block done/partial, records actual minutes).

## Depends on (service interfaces only)
sessions, practice, tracks, habits, applications, profile.
