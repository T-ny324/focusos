# features/planner

Owned by the frontend-feature-builder for the `planner` feature. Mirror the backend module's `schemas.py` in
`types.ts`; put the page component in `PlannerPage.tsx` and export it for `src/app/routes.tsx`.

## M2 additions

- `useGenerateDraft()` (`POST /planner/generate`, 409 not toasted) and `useDraftFlow()` (generate + the
  "Replace the current draft?" confirm on 409-draft-exists, server-message toast on 409-in-progress). Both
  exported from `index.ts`, as is the `GenerateRequest` type.
- Planner page: **Generate draft** button, hotkey `mod+g` ("Generate a draft plan for this day"). `shift+g`
  is not expressible in the registry (shift is dropped for printable keys; bare `g` starts `g <key>` nav).
- Block rows show a muted kind tag when not `focus`; `review` blocks in `PlanBlockList` show the live due count
  (`useReviewSummary().due_today`) and a **Review** button opening `ReviewDialog`. Planner page `r` opens the
  same dialog when the next planned block is a review block.
- `generate` returns `GenerateResult` (`plan`, `unplaced_top3`, `dropped_minutes`); the toast reads
  "Draft: N blocks, M min · couldn't place: X; Y · N min dropped (over budget)". The 409 confirm title is
  "Replace your manual plan?" when the server message says manual, else "Replace the current draft?".
- Pure helpers in `plan.ts`: `isReplaceableConflict`, `draftSummary`, `replaceDialogTitle`, `replaceDialogBody`, `reviewDueLabel`, `reviewItemsLabel`.
