# features/braingym

Tier-3 "brain gym" (M2): Rubik's cube timer, algorithm checklist, chess log. Mirrors
`backend/modules/braingym` (`types.ts` = `schemas.py`).

## Exports (`index.ts`)

`BraingymPage`, `useSolveStats`, `useChessSummary`, and the API types.

## Files

- `timer.ts` pure reducer `idle → holding → ready → running → stopped` (hold 300 ms); `scramble.ts` 20-move
  WCA-style scrambles; `format.ts` `formatMs` / `formatSolve` / `formatStat`. All unit-tested.
- `CubeTimer.tsx` thin view over the reducer; `AlgorithmList.tsx`; `ChessLog.tsx` + `ChessDialog.tsx`.
- `api.ts` query keys (`braingymKeys`) and hooks; every mutation invalidates `['braingym']` and `['today']`.

## Hotkeys (group "Brain gym")

`space` hold ≥ 0.3 s → green, release starts, any key stops and logs the solve · `2` toggle +2 · `x` toggle
DNF · `n` new scramble · `backspace` delete last solve (confirm) · `a` add algorithm · `c` log chess.
All are disabled while a dialog is open. Chess dialog: `1/2/3` kind, `w/l/d` result (games), Enter submits.

## Endpoints

`POST/GET /braingym/solves`, `GET /solves/stats`, `DELETE /solves/{id}`; `GET/POST /algorithms`,
`PUT/DELETE /algorithms/{id}`; `POST/GET /chess`, `GET /chess/summary`, `DELETE /chess/{id}`.

## Notes

- Solves have no PUT: `2` / `x` POST a copy with the new penalty, then DELETE the original (new id, new
  `solved_at`). Pressing the same key again clears the penalty.
- Timing uses `performance.now()` in the browser; the time is sent as `time_ms` on stop.
