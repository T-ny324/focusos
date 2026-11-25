# features/settings

Owned by the frontend-feature-builder for the `settings` feature. Mirror the backend module's `schemas.py` in
`types.ts`; put the page component in `SettingsPage.tsx` and export it for `src/app/routes.tsx`.

## Learning tracks card

Settings hosts the "Learning tracks" card (`features/tutor/LearningTracksEditor`), mounted right before "Stats attributes": add, edit, reorder (swaps `sort_order`), archive/restore tracks, and manage each track's topics (add, rename, move, archive/restore). Errors such as duplicate names surface as toasts.
