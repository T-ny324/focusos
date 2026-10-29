# features/planner

Owned by the frontend-feature-builder for the `planner` feature. Mirror the backend module's `schemas.py` in
`types.ts`; put the page component in `PlannerPage.tsx` and export it for `src/app/routes.tsx`.

## M2 additions

- `useGenerateDraft()` (`POST /planner/generate`, 409 not toasted) and `useDraftFlow()` (generate + the
  "Replace the current draft?" confirm on 409-draft-exists, server-message toast on 409-in-progress). Both
  exported from `index.ts`, as is the `GenerateRequest` type.
- Planner page: **Generate draft** button, hotkey `mod+g` ("Generate a draft plan for this day"). `shift+g`
  is not expressible in the registry (shift is dropped for printable keys; bare `g` starts `g <key>` nav).
- Block rows show a muted kind tag when not `focus`; `review` blocks show "N items" (`review_item_ids`).
- Pure helpers in `plan.ts`: `isReplaceableConflict`, `draftSummary`, `reviewItemsLabel`.
