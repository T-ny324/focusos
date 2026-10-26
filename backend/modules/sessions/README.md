# sessions

Focus timer (Pomodoro 25/5, deep-work 50/10, free-run), per-session intention, pause/resume, distraction log
(one keystroke, timer keeps running), self-rated focus and outcome.

## Public interface
`service.SessionsService(session)` and `schemas.*`. The server owns `started_at`; the browser only ticks.

## Endpoints (prefix `/api/sessions`) — see `router.py` for the M1 list.

## Events
- Publishes: `SessionStarted`, `SessionCompleted`, `DistractionLogged`.
- Consumes: none. (`plan_block_id` is an opaque int; the planner subscribes to `SessionCompleted`.)

## Rules
- Exactly one running/paused session at a time; `start` returns 409 otherwise.
- `actual_minutes = (ended_at - started_at) - paused_seconds`, rounded to the nearest minute, min 1.
- `day_key` is fixed at start using the 04:00 rollover.
