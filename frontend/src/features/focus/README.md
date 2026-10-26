# features/focus

The focus timer page (`/focus`) and the running-session pieces other pages embed. Consumes
`backend/modules/sessions` (`/api/sessions/*`); `types.ts` mirrors its `schemas.py`.

## Public exports (`index.ts`)

- `FocusPage` — the route component. Open session: big clock (countdown, count-up for a free run,
  `+mm:ss` in the warn colour once past the block; it never auto-finishes), intention (click / `e` to
  edit), track, state, distraction log, pause/resume (`space`), distraction (`d`), finish (`f`). Idle:
  inline `StartSessionDialog`, today's summary, today's sessions.
- `SessionBanner` — compact strip for other pages; null when nothing is open or on `/focus`.
- `DistractionHotkey` — app-wide `d` (mount once in `app/GlobalActions.tsx`). Renders nothing until
  pressed; toasts "No session running" otherwise. The page's own `d` steps aside while it is mounted.
- `StartSessionDialog` — inline (`inline`) or modal (`open`/`onClose`), with `prefill`
  (`track_key`, `intention`, `preset`, `plan_block_id`, `planned_minutes`) and `onStarted(session)`.
- `useCurrentSession()`, `useTodaySummary(dayKey?)`, `useSessionsToday(dayKey?)`, `focusKeys`.

## Rules

- The server owns `started_at` / `paused_at` / `paused_seconds`; the browser only ticks (`tick.ts`,
  one shared 1 s interval) and recomputes with the pure functions in `timer.ts` (tested).
- Query keys live under `['focus', …]`; every mutation invalidates `['focus']` and `['today']`.
- Hotkeys are grouped as "Focus" and registered only where they apply; `hotkeys.ts` keeps handlers
  pointed at the latest render.
