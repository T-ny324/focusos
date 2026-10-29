# features/today

Composition page; every card self-fetches in parallel (no aggregator endpoint).

## M2 additions

- "Reviews" stat from `usePracticeToday().due_reviews` (`dueReviewsLine` in `today.ts`), links to `/practice`
  where `g q`, then `r` starts the review.
- Applications `NextActionsCard` (right column; a muted one-liner when there is nothing) and projects
  `NextActionsList` under a "Projects" card (hidden when empty), below Plan/Habits.
- No hotkeys registered by this feature.
