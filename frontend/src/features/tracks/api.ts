import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useToast } from '@/components/ui'
import { api, qs } from '@/lib/api'
import { todayKey } from '@/lib/time'
import { isoWeekBounds } from './progress'
import type {
  CurriculumItemCreate,
  CurriculumItemOut,
  CurriculumItemUpdate,
  CurriculumProgress,
  ProjectCreate,
  ProjectLogCreate,
  ProjectLogOut,
  ProjectOut,
  ProjectUpdate,
  Track,
  TrackCreate,
  TrackProgress,
  TrackUpdate,
} from './types'

export const trackKeys = {
  all: ['tracks'] as const,
  list: (includeInactive = false) => ['tracks', 'list', includeInactive] as const,
  items: (trackKey?: string) => ['tracks', 'items', trackKey ?? 'all'] as const,
  progress: ['tracks', 'progress'] as const,
  projects: (trackKey?: string, includeDone = false) =>
    ['tracks', 'projects', trackKey ?? 'all', includeDone] as const,
  projectLog: (id: number, limit = 50) => ['tracks', 'project-log', id, limit] as const,
}

export function fetchTracks(includeInactive = false): Promise<Track[]> {
  return api.get<Track[]>(`/tracks${qs({ include_inactive: includeInactive || undefined })}`)
}

/** Shared by several features (focus, planner, today). Tracks rarely change: cached for a minute. */
export function useTracks(includeInactive = false, options: { enabled?: boolean } = {}) {
  return useQuery({
    queryKey: trackKeys.list(includeInactive),
    queryFn: () => fetchTracks(includeInactive),
    staleTime: 60_000,
    enabled: options.enabled ?? true,
  })
}

export function trackByKey(tracks: Track[] | undefined, key: string): Track | undefined {
  return tracks?.find((t) => t.key === key)
}

/** Curriculum items, ordered by (track_key, order, id). No `trackKey` → every track. */
export function fetchItems(trackKey?: string): Promise<CurriculumItemOut[]> {
  return api.get<CurriculumItemOut[]>(`/tracks/items${qs({ track_key: trackKey })}`)
}

export function useItems(trackKey?: string) {
  return useQuery({
    queryKey: trackKeys.items(trackKey),
    queryFn: () => fetchItems(trackKey),
  })
}

export function fetchProgress(): Promise<TrackProgress[]> {
  return api.get<TrackProgress[]>('/tracks/progress')
}

/** Per-track item counts and this ISO week's logged minutes vs the weekly target. */
export function useTrackProgress() {
  return useQuery({
    queryKey: trackKeys.progress,
    queryFn: fetchProgress,
    staleTime: 15_000,
  })
}

// --- mutations -----------------------------------------------------------------
// Every write invalidates the whole feature (lists, items, progress) and Today, whose weekly
// Tier-1 minutes and curriculum counts come from here. Errors surface as a toast; callers may
// still pass their own `onSuccess` for a confirmation toast.

function useTracksMutation<TVars, TOut>(
  mutationFn: (vars: TVars) => Promise<TOut>,
  errorFallback: string,
) {
  const qc = useQueryClient()
  const { toastError } = useToast()
  return useMutation({
    mutationFn,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: trackKeys.all })
      void qc.invalidateQueries({ queryKey: ['today'] })
    },
    onError: (err) => toastError(err, errorFallback),
  })
}

/** PATCH /tracks/{key} */
export function useUpdateTrack() {
  return useTracksMutation(
    ({ key, patch }: { key: string; patch: TrackUpdate }) =>
      api.patch<Track>(`/tracks/${encodeURIComponent(key)}`, patch),
    'Could not save the track',
  )
}

/** POST /tracks (409 when the key exists) */
export function useCreateTrack() {
  return useTracksMutation(
    (body: TrackCreate) => api.post<Track>('/tracks', body),
    'Could not create the track',
  )
}

/** POST /tracks/items */
export function useCreateItem() {
  return useTracksMutation(
    (body: CurriculumItemCreate) => api.post<CurriculumItemOut>('/tracks/items', body),
    'Could not add the item',
  )
}

/** PATCH /tracks/items/{id} */
export function useUpdateItem() {
  return useTracksMutation(
    ({ id, patch }: { id: number; patch: CurriculumItemUpdate }) =>
      api.patch<CurriculumItemOut>(`/tracks/items/${id}`, patch),
    'Could not update the item',
  )
}

/** DELETE /tracks/items/{id} (progress log rows cascade) */
export function useDeleteItem() {
  return useTracksMutation(
    (id: number) => api.delete<void>(`/tracks/items/${id}`),
    'Could not delete the item',
  )
}

/** POST /tracks/items/{id}/progress */
export function useSetProgress() {
  return useTracksMutation(
    ({ id, body }: { id: number; body: CurriculumProgress }) =>
      api.post<CurriculumItemOut>(`/tracks/items/${id}/progress`, body),
    'Could not log progress',
  )
}

export interface TrackSessionMinutes {
  track_key: string
  minutes: number
  sessions: number
}

/** Finished focus-session minutes per track for the ISO week of `dayKey` (default: today). */
export function useWeekSessionMinutes(dayKey?: string) {
  const { start, end } = isoWeekBounds(dayKey ?? todayKey())
  return useQuery({
    queryKey: [...trackKeys.all, 'week-sessions', start, end] as const,
    queryFn: () => api.get<TrackSessionMinutes[]>(`/sessions/by-track${qs({ start, end })}`),
    staleTime: 30_000,
  })
}

// --- projects (M2) -------------------------------------------------------------
// Project writes invalidate trackKeys.all too (progress minutes include project log minutes).

/** Projects ordered active, paused, done. Done ones only with `includeDone`. */
export function useProjects(trackKey?: string, includeDone = false) {
  return useQuery({
    queryKey: trackKeys.projects(trackKey, includeDone),
    queryFn: () =>
      api.get<ProjectOut[]>(
        `/tracks/projects${qs({ track_key: trackKey, include_done: includeDone || undefined })}`,
      ),
  })
}

/** Newest-first log entries of one project. Pass `null` to stay idle. */
export function useProjectLog(projectId: number | null, limit = 5) {
  return useQuery({
    queryKey: trackKeys.projectLog(projectId ?? -1, limit),
    queryFn: () => api.get<ProjectLogOut[]>(`/tracks/projects/${projectId}/log${qs({ limit })}`),
    enabled: projectId !== null,
  })
}

/** POST /tracks/projects */
export function useCreateProject() {
  return useTracksMutation(
    (body: ProjectCreate) => api.post<ProjectOut>('/tracks/projects', body),
    'Could not create the project',
  )
}

/** PATCH /tracks/projects/{id} */
export function useUpdateProject() {
  return useTracksMutation(
    ({ id, patch }: { id: number; patch: ProjectUpdate }) =>
      api.patch<ProjectOut>(`/tracks/projects/${id}`, patch),
    'Could not update the project',
  )
}

/** DELETE /tracks/projects/{id} (entries cascade) */
export function useDeleteProject() {
  return useTracksMutation(
    (id: number) => api.delete<void>(`/tracks/projects/${id}`),
    'Could not delete the project',
  )
}

/** POST /tracks/projects/{id}/log (409 when the project is done) */
export function useLogProjectEntry() {
  return useTracksMutation(
    ({ id, body }: { id: number; body: ProjectLogCreate }) =>
      api.post<ProjectLogOut>(`/tracks/projects/${id}/log`, body),
    'Could not log the work',
  )
}

/** DELETE /tracks/projects/{id}/log/{entry_id} (204) */
export function useDeleteProjectLogEntry() {
  return useTracksMutation(
    ({ id, entryId }: { id: number; entryId: number }) =>
      api.delete<void>(`/tracks/projects/${id}/log/${entryId}`),
    'Could not delete the log entry',
  )
}
