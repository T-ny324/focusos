import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, qs } from '@/lib/api'
import type {
  ProgressOut,
  TopicCreate,
  TopicOut,
  TopicUpdate,
  TrackCreate,
  TrackOut,
  TrackUpdate,
} from './types'

export const tutorKeys = {
  all: ['tutor'] as const,
  tracks: (includeArchived: boolean) => ['tutor', 'tracks', includeArchived] as const,
  progress: (includeArchived: boolean) => ['tutor', 'progress', includeArchived] as const,
  topics: (track: string | null, includeArchived: boolean) =>
    ['tutor', 'topics', track, includeArchived] as const,
}

const enc = encodeURIComponent

export const fetchLearningTracks = (includeArchived: boolean) =>
  api.get<TrackOut[]>(`/tutor/tracks${qs({ include_archived: includeArchived })}`)
export const fetchProgress = (includeArchived: boolean) =>
  api.get<ProgressOut>(`/tutor/progress${qs({ include_archived: includeArchived })}`)
export const fetchTopics = (track: string | null, includeArchived: boolean) =>
  api.get<TopicOut[]>(
    `/tutor/topics${qs({ track: track ?? undefined, include_archived: includeArchived })}`,
  )

export function useLearningTracks(includeArchived = false) {
  return useQuery({
    queryKey: tutorKeys.tracks(includeArchived),
    queryFn: () => fetchLearningTracks(includeArchived),
    staleTime: 30_000,
  })
}

export function useProgress(includeArchived = true) {
  return useQuery({
    queryKey: tutorKeys.progress(includeArchived),
    queryFn: () => fetchProgress(includeArchived),
    staleTime: 30_000,
  })
}

export function useTopics(track: string | null = null, includeArchived = false) {
  return useQuery({
    queryKey: tutorKeys.topics(track, includeArchived),
    queryFn: () => fetchTopics(track, includeArchived),
    staleTime: 30_000,
  })
}

/** Track and topic changes move progress, the stats radar, due items and plan coverage. */
function useTutorMutation<TVars, TOut>(mutationFn: (vars: TVars) => Promise<TOut>) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () => {
      for (const key of [['tutor'], ['profile'], ['planner'], ['today']]) {
        void qc.invalidateQueries({ queryKey: key })
      }
    },
  })
}

export function useCreateTrack() {
  return useTutorMutation((body: TrackCreate) => api.post<TrackOut>('/tutor/tracks', body))
}

export function useUpdateTrack() {
  return useTutorMutation(({ slug, body }: { slug: string; body: TrackUpdate }) =>
    api.patch<TrackOut>(`/tutor/tracks/${enc(slug)}`, body),
  )
}

export function useArchiveTrack() {
  return useTutorMutation((slug: string) =>
    api.post<TrackOut>(`/tutor/tracks/${enc(slug)}/archive`, {}),
  )
}

export function useRestoreTrack() {
  return useTutorMutation((slug: string) =>
    api.post<TrackOut>(`/tutor/tracks/${enc(slug)}/restore`, {}),
  )
}

export function useCreateTopic() {
  return useTutorMutation((body: TopicCreate) => api.post<TopicOut>('/tutor/topics', body))
}

export function useUpdateTopic() {
  return useTutorMutation(({ id, body }: { id: number; body: TopicUpdate }) =>
    api.patch<TopicOut>(`/tutor/topics/${id}`, body),
  )
}

export function useMoveTopic() {
  return useTutorMutation(({ id, track }: { id: number; track: string }) =>
    api.post<TopicOut>(`/tutor/topics/${id}/move`, { track }),
  )
}

export function useArchiveTopic() {
  return useTutorMutation((id: number) => api.post<TopicOut>(`/tutor/topics/${id}/archive`, {}))
}

export function useRestoreTopic() {
  return useTutorMutation((id: number) => api.post<TopicOut>(`/tutor/topics/${id}/restore`, {}))
}
