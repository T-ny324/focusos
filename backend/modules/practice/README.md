# practice

Unified question log for probability, brainteasers / mental maths and LeetCode, with per-topic accuracy and
speed stats (M1), and a mistake-driven spaced-repetition queue (M2, SM-2).

## Public interface
`service.PracticeService(session)` and `schemas.*`.

## Events
- Publishes: `QuestionLogged`, `ReviewItemReviewed`.
- Consumes: none.

## Rules
- Friction budget: logging a question must take < 20 s — `quick_defaults` and `tag_autocomplete` exist for this.
- Topics are stored lower-case, kebab-case, de-duplicated.
- M2: any `failed` or `hint` outcome creates a review item due tomorrow; SM-2 with ease floor 1.3,
  results again/hard/good/easy ↔ quality 1/3/4/5.
