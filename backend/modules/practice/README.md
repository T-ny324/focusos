# practice

Unified question log for probability, brainteasers / mental maths and LeetCode, with per-topic accuracy and
speed stats (M1), and a mistake-driven spaced-repetition queue (M2, SM-2).

## Public interface
`service.PracticeService(session)` and `schemas.*`. Unknown question ids raise `service.QuestionNotFoundError`, unknown review items
`service.ReviewItemNotFoundError` (the router maps both to 404). Leaf module: imports only `backend.core.*`.

## Endpoints (prefix `/api/practice`)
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
| GET | `/reviews/due?day_key=&limit=` | `list[ReviewItemOut]` (M2), limit 1-500, default 50 |
| GET | `/reviews/summary` | `ReviewQueueSummary` (M2) |
| POST | `/reviews/{id}` | `ReviewRequest` → `ReviewItemOut`; 404 unknown |
| DELETE | `/reviews/{id}` | **204** ("I know this now"); 404 unknown |
| POST | `/questions/{id}/enqueue` | `ReviewItemOut`, **201** if created, **200** if it already existed; 404 unknown question |

Day-key query params are `YYYY-MM-DD` (422 otherwise); an empty string means "no bound". `limit` is
1–1000 (default 200) on `/questions`, 1–100 (default 10) on `/tags`; `weeks` is 1–104.

## Model
`questions`: id, kind, source, title, topics (JSON list of normalised tags), difficulty 1–5, outcome,
time_minutes, language, insight, url, logged_at (`UTCDateTime`), day_key, review_item_id (plain nullable
int, no FK to avoid a circular reference; the service keeps it in sync). Indexes on kind, logged_at, day_key.
`review_items` (M2): id, question_id (FK questions, CASCADE, unique), ease (2.5), interval_days (1),
due_day (indexed), reps, lapses, last_result, last_reviewed_day, created_at, updated_at.
`review_log` (M2): id, review_item_id (FK, CASCADE), question_id, result, time_minutes, note, ease_after,
interval_after, day_key, created_at — one row per `review()` call.

## Events
- Publishes: `QuestionLogged` on create only (PUT and DELETE publish nothing); `ReviewItemReviewed` after every `review()` commit (M2).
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
- **outcome_counts(kind, start, end)**: `{outcome: n}` over an inclusive range (aggregate, never capped;
  the profile stats radar uses it for practice accuracy).
- **topic_stats(start, end)**: per (topic, kind) over an inclusive range: attempts, solved,
  accuracy = solved/attempts, avg_minutes over rows that have `time_minutes` (`None` if none),
  last_attempt_day. Sorted weakest first: accuracy asc, attempts desc, topic, kind. Untagged questions
  contribute nothing.
- **accuracy_trend(weeks)**: per ISO week × kind for the last N weeks ending with the current one; only
  weeks with attempts appear; oldest first, kinds in enum order. attempts, accuracy, avg_minutes.
- **Review items**: `log_question` with outcome `failed`/`hint` creates a `ReviewItem` due the day after the
  question's `day_key` (ease 2.5, interval 1, reps 0, lapses 0) and sets `Question.review_item_id`.
  `update_question` does the same if the new outcome is failed/hint and no item exists; it never deletes one.
  Deleting a question cascades to its item and log rows.
- **`QuestionCreate.auto_enqueue`** (default true, not stored): false skips the automatic review item on
  create and PUT — for callers with their own spaced repetition (the tutor module mirrors attempts this way).
- **enqueue(question_id)**: manual add for any outcome, idempotent (existing item returned unchanged).
  **dequeue(item_id)** deletes the item and clears `Question.review_item_id`.
- **due_reviews(day_key, limit)**: `due_day <= day_key` (default today), ordered due_day asc, lapses desc,
  id asc; limit floors at 1, capped at 500; the question is eager-loaded (`selectinload`), so a list costs a bounded
  number of statements (no N+1). `due_count` is an unlimited COUNT and feeds
  `today().due_reviews`. `queue_summary()`: due_today, due_tomorrow, total_items, reviewed_today (logical day, 04:00 rollover).
- **review(item_id, ReviewRequest)** — SM-2, quality again/hard/good/easy = 1/3/4/5.
  q < 3 (again): ease is **unchanged** (standard SM-2), reps = 0, interval = 1, lapses += 1.
  Otherwise ease' = max(1.3, ease + 0.1 - (5-q)(0.08 + (5-q)0.02)) rounded to 2 dp (stored and returned
  rounded, so `1.4000000000000001` never appears), reps += 1; interval = 1 (reps 1), 6 (reps 2), else max(1, round(previous interval x ease')).
  due_day = today + interval; last_result/last_reviewed_day/updated_at set; a `ReviewLog` row is written;
  commit, then `ReviewItemReviewed` is published. Early review (not yet due) is allowed.

## Tests
`uv run pytest backend/modules/practice -q` — fixtures in `tests/conftest.py` (`svc`, `log`,
`frozen_now` patches `service.now_utc`; `at(day)` builds a UTC instant inside a logical day).
