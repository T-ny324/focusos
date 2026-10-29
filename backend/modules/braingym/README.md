# braingym

Tier 3 "brain gym": Rubik's cube timer with WCA-style averages (ao5/ao12/ao100) and an algorithm checklist,
plus a chess log (games, puzzles, study, optional rating). Track keys: `cube`, `chess`, `puzzles`.
Leaf module: imports only `backend.core.*`. Status: **M2 implemented**.

## Public interface
- `service.BraingymService(session)` — `log_solve`, `set_penalty`, `delete_solve`, `list_solves`, `solve_stats`,
  `list_algorithms`, `create_algorithm`, `update_algorithm`, `delete_algorithm`, `log_chess`,
  `delete_chess`, `list_chess`, `chess_summary`, `minutes_on_day(day_key)`.
  Unknown ids raise `SolveNotFoundError` / `AlgorithmNotFoundError` / `ChessEntryNotFoundError`
  (all `LookupError`); an invalid chess entry raises `ValueError`.
- `service.average_of(effective: list[int | None]) -> int | None` — pure WCA window average.
- `schemas.*` — `SolveCreate/Out/Stats`, `AlgorithmCreate/Out`, `ChessEntryCreate/Out`, `ChessSummary`.

## Tables
- `cube_solves`: `id`, `time_ms`, `penalty` (none / `+2` / dnf), `scramble`, `event` (indexed, default
  `333`), `notes`, `solved_at` (indexed), `day_key` (indexed).
- `cube_algorithms`: `id`, `name`, `group` (column `alg_group`, since `group` is reserved SQL),
  `notation`, `learned`, `notes`, `learned_at`.
- `chess_entries`: `id`, `kind` (game / puzzles / study), `result`, `color`, `opening`, `time_control`,
  `puzzles_count`, `rating`, `minutes`, `url`, `notes`, `logged_at` (indexed), `day_key` (indexed).

## Endpoints (prefix `/api/braingym`)
| Method | Path | Returns | Notes |
|---|---|---|---|
| POST | `/solves` | 201 `SolveOut` | |
| GET | `/solves?event=333&limit=100` | `list[SolveOut]` | newest first; `limit` 1..1000 |
| GET | `/solves/stats?event=333` | `SolveStats` | declared before `/solves/{id}` |
| PATCH | `/solves/{id}` | `SolveOut` | body `{"penalty": "none"\|"+2"\|"dnf"}`; 404 if unknown; no event, `solved_at`/`day_key` unchanged |
| DELETE | `/solves/{id}` | 204 | 404 if unknown |
| GET | `/algorithms` | `list[AlgorithmOut]` | ordered by group, name |
| POST | `/algorithms` | 201 `AlgorithmOut` | |
| PUT | `/algorithms/{id}` | `AlgorithmOut` | replaces every field; 404 if unknown |
| DELETE | `/algorithms/{id}` | 204 | 404 if unknown |
| POST | `/chess` | 201 `ChessEntryOut` | 422 for a game without a valid result |
| GET | `/chess?limit=100` | `list[ChessEntryOut]` | newest first; `limit` 1..1000 |
| GET | `/chess/summary` | `ChessSummary` | |
| DELETE | `/chess/{id}` | 204 | 404 if unknown |

## Events
- Publishes (after commit): `CubeSolveLogged(solve_id, time_ms, day_key)`,
  `ChessEntryLogged(entry_id, kind, minutes, day_key)`.
- Consumes: none.

## Rules
**Solves**
- `effective_ms`: penalty none → `time_ms`; `+2` → `time_ms + 2000`; dnf → `None`.
- `solved_at = now_utc()`, `day_key = day_key_for(solved_at)` (04:00 rollover).
- `average_of(window)`: fewer than 3 values → `None`. Trim `t` from each end (a DNF is the worst):
  `t = 1` for windows under 100 (drop best and worst, at most 1 DNF), `t = ceil(0.05·n)` for `n >= 100`
  (5 for ao100, at most 5 DNFs). More DNFs than `t` → `None`; otherwise the rounded mean of the rest.
  `[10,12,11,None,13]` → 10 and the DNF dropped → mean(12,11,13) = 12. `best_ao12` is unchanged.
- `solve_stats(event)`: `count`; `best_ms` = min effective (non-DNF); `mean_ms` = rounded mean of non-DNF
  effective times (None if none). `ao5/ao12/ao100` = `average_of` the N most recent solves (None when
  fewer than N). `best_ao5/best_ao12` = minimum over every rolling window of N consecutive solves in
  chronological order (None if fewer than N or every window is DNF). `today_count`, `dnf_count` (DNF solves in the whole history) = solves whose
  `day_key == today_key()`. Empty event → count 0 and everything else None.

**Algorithms**
- `update_algorithm` is a full replace (PUT). `learned` turning true stamps `learned_at` once (a repeat
  true keeps the original stamp); turning false clears it. Creating with `learned=true` stamps it too.

**Chess**
- `game` requires `result` in {win, loss, draw} (case-insensitive, stored lower-case) else `ValueError`
  (422). `puzzles` stores `puzzles_count` (0 if omitted); a `game` or `study` ignores `puzzles_count`;
  `study` and `puzzles` ignore `result`. Strings are stripped (blank → null); `color` is lower-cased.
- `chess_summary`: games/wins/losses/draws; `win_rate = wins / games` rounded to 4 dp (None with no
  games); `puzzles_total`; `latest_rating` = rating of the newest entry that has one;
  `openings_studied` = distinct non-empty openings, most recent first, max 10; `minutes_total`.
- `minutes_on_day(day_key)` = chess minutes that day + that day's solve time in minutes (sum of
  `time_ms` / 60000, rounded half-up). A solve's time counts as practice time.

## Tests
`uv run pytest backend/modules/braingym -q` — `tests/test_cube.py` (average maths, stats, algorithms,
cube routes) and `tests/test_chess.py` (validation, summary, `minutes_on_day`, events, chess routes).
`tests/conftest.py` freezes the clock by monkeypatching `service.now_utc` / `service.today_key`;
events are captured by subscribing on `backend.core.events.bus`.
