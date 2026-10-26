# tracks

Priority tracks (Tier 1–3 with weights and weekly targets), curricula (ordered milestones/lessons/modules per
track — the TradingInterview module tracker is curriculum items on the `tradinginterview` track), and
engineering project logs.

## Public interface
- `service.TracksService(session)`; `service.TrackNotFoundError`.
- `schemas.*`.
- Seed: `tracks.items[]` in `seed/tracks.yaml` (matched by `key`).

## Endpoints (prefix `/api/tracks`)
| Method | Path | Milestone |
|---|---|---|
| GET | `` | M0 |
| PATCH | `/{key}` | M0 (weight, target, url, preset…) |
| POST | `` | M1 |
| GET / POST | `/items?track_key=` | M1 |
| PATCH / DELETE | `/items/{id}` | M1 |
| POST | `/items/{id}/progress` | M1 (`CurriculumProgress`) |
| GET | `/progress` | M1 |
| GET / POST | `/projects` | M2 |
| PATCH | `/projects/{id}` | M2 |
| POST | `/projects/{id}/log` | M2 |

## Events
- Publishes: `CurriculumItemUpdated`, `ProjectLogged`.
- Consumes: none.

## Notes
- `track.key` is the foreign identity used by every other module (as a plain string, no FK across modules).
- No scraping of TradingInterview: progress is logged manually; `url` is an outbound link only.
