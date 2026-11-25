# features/profile

Owned by the frontend-feature-builder for the `profile` feature. Mirror the backend module's `schemas.py` in
`types.ts`; put the page component in `ProfilePage.tsx` and export it for `src/app/routes.tsx`.

## Learning progress card

The Profile page shows `features/tutor/ProgressCard` above the Stats card: overall and per-track progress from `GET /api/tutor/progress` (active tracks, expandable topic levels, archived tracks collapsed with Restore). Editing lives in Settings → Learning tracks.
