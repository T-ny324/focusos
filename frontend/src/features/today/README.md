# features/today

Composition page; every card self-fetches in parallel (no aggregator endpoint).

## M2 additions

- "Reviews" stat from `usePracticeToday().due_reviews` (`dueReviewsLine` in `today.ts`), links to `/practice`
  where `g q`, then `r` starts the review.
- Applications `NextActionsCard` (right column; a muted one-liner when there is nothing) and projects
  `NextActionsList` under a "Projects" card (hidden when empty), below Plan/Habits.
- No hotkeys registered by this feature.

## Day plans (2026-11)

- The Plan card is now `DayPlanCard` from `features/planner` (date navigation, per-block actions, coverage,
  deferred notes, carry-over banner). Endpoints: `GET /planner/day`, `PATCH /planner/blocks/{id}`,
  `POST /planner/blocks/{id}/move`, `POST /planner/day/carry-over`. Hotkeys (group "Today"): `left`, `right`, `t`.
