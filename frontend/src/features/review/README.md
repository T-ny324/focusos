# features/review

Owned by the frontend-feature-builder for the `review` feature. Mirror the backend module's `schemas.py` in
`types.ts`; put the page component in `ReviewPage.tsx` and export it for `src/app/routes.tsx`.

## M2 additions

- `MorningPlanCard`: once the top 3 is saved, a secondary "Draft the day from these →" button calls the
  planner's `useDraftFlow` with `top3` and navigates to `/planner`. Button or `mod+g` (group Review, while the
  card is active); `mod+enter` stays "submit morning plan". Copy states it is a rule-based draft, not a recommendation.
