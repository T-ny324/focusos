# practice

Unified question log for probability, brainteasers / mental maths and LeetCode, with per-topic accuracy and
speed stats (M1), and a mistake-driven spaced-repetition queue (M2, SM-2).

## Public interface
`service.PracticeService(session)` and `schemas.*`. Unknown ids raise `service.QuestionNotFoundError`
(the router maps it to 404). Leaf module: imports only `backend.core.*`.

## Endpoints (prefix `/api/practice`) — M1
| Method | Path | Body → response |
|---|---|---|
| POST | `/questions` | `QuestionCreate` → `QuestionOut`, **201** |
| GET | `/questions?start=&end=&kind=&limit=` | `list[QuestionOut]`, newest first |
| PUT | `/questions/{id}` | `QuestionCreate` → `QuestionOut` (full replacement) |
| DELETE | `/questions/{id}` | **204** |
| GET | `/quick-defaults?kind=` | `QuickDefaults` |
| GET | `/tags?prefix=&kind=&limit=` | `list[str]` |
| GET | `/today?day_key=` | `TodayPractice` |
| GET | `/topics?start=&end=` | `list[TopicStat]`, weakest first |
| GET | `/trend?weeks=12` | `list[AccuracyTrendPoint]`, oldest first |

Day-key query params are `YYYY-MM-DD` (422 otherwise); an empty string means "no bound". `limit` is
1–1000 (default 200) on `/questions`, 1–100 (default 10) on `/tags`; `weeks` is 1–104.
M2 endpoints (`/reviews/due`, `POST /reviews/{id}`, `POST /questions/{id}/enqueue`) are not mounted yet.

## Model
`questions`: id, kind, source, title, topics (JSON list of normalised tags), difficulty 1–5, outcome,
time_minutes, language, insight, url, logged_at (`UTCDateTime`), day_key, review_item_id (nullable int;
becomes an FK when the M2 review table lands). Indexes on kind, logged_at, day_key.

## Events
- Publishes: `QuestionLogged` on create only (PUT and DELETE publish nothing); `ReviewItemReviewed` (M2).
- Consumes: none.

## Rules
- **Friction budget**: logging a question must take < 20 s — `quick_defaults` and `tag_autocomplete`
  exist for this. `QuestionCreate` strips surrounding whitespace from strings.
- **Topics** (`topics.normalise_topic`, applied on create and PUT): lower-case, trim, spaces and
  underscores → hyphens, characters outside `[a-z0-9-]` dropped (before hyphens are collapsed, so
  `dp / graphs` → `dp-graphs`), repeated hyphens collapsed, hyphens trimmed at the ends; empties dropped
  and duplicates removed preserving first occurrence. Autocomplete prefixes are normalised the same way.
- **quick_defaults(kind)**: kind = the requested one, else the kind of the most recently logged question
  (by `logged_at`), else `probability`. `source`/`language` come from the most recent question of that
  kind (`None` if none). `recent_sources`: up to 8 distinct sources of that kind, most recent first.
  `recent_topics`: up to 12 topics of that kind by frequency, then most recent use, then alphabetical.
- **tag_autocomplete(prefix, kind, limit)**: topics starting with the normalised prefix (empty = all),
  most-used first, ties by most recent use then alphabetical; optional kind filter; limit floors at 1.
- **log_question**: `logged_at` defaults to now (naive input is taken as UTC); `day_key` is derived from
  `logged_at` with the 04:00 Europe/London rollover. Publishes `QuestionLogged` after commit.
- **update_question** has PUT semantics: every field is replaced from the body (schema defaults apply to
  omitted ones), topics re-normalised, `day_key` recomputed. Exception: an omitted `logged_at` keeps the
  original timestamp, so editing an insight never moves a question into today's stats. No event.
- **list_questions**: newest first (`logged_at` desc, id desc); `start`/`end` are inclusive day keys;
  kind filter; limit capped at 1000.
- **today(day_key)**: total, `by_kind` with every `QuestionKind` present (0 where empty), solved,
  failed_or_hint, `due_reviews` (0 until M2). `counts_by_kind(day_key)` returns the same dict for the
  planner's minimum-viable-day check.
- **topic_stats(start, end)**: per (topic, kind) over an inclusive range: attempts, solved,
  accuracy = solved/attempts, avg_minutes over rows that have `time_minutes` (`None` if none),
  last_attempt_day. Sorted weakest first: accuracy asc, attempts desc, topic, kind. Untagged questions
  contribute nothing.
- **accuracy_trend(weeks)**: per ISO week × kind for the last N weeks ending with the current one; only
  weeks with attempts appear; oldest first, kinds in enum order. attempts, accuracy, avg_minutes.
- M2: any `failed` or `hint` outcome creates a review item due tomorrow; SM-2 with ease floor 1.3,
  results again/hard/good/easy ↔ quality 1/3/4/5. `due_reviews`, `review`, `enqueue` raise
  `NotImplementedError` until then.

## Tests
`uv run pytest backend/modules/practice -q` — fixtures in `tests/conftest.py` (`svc`, `log`,
`frozen_now` patches `service.now_utc`; `at(day)` builds a UTC instant inside a logical day).
