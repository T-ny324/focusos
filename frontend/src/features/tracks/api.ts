import { useQuery } from '@tanstack/react-query'
import { api, qs } from '@/lib/api'
import type { Track } from './types'

export const trackKeys = {
  all: ['tracks'] as const,
  list: (includeInactive = false) => ['tracks', 'list', includeInactive] as const,
}

export function fetchTracks(includeInactive = false): Promise<Track[]> {
  return api.get<Track[]>(`/tracks${qs({ include_inactive: includeInactive || undefined })}`)
}

/** Shared by several features (focus, planner, today). Tracks rarely change: cached for a minute. */
export function useTracks(includeInactive = false) {
  return useQuery({
    queryKey: trackKeys.list(includeInactive),
    queryFn: () => fetchTracks(includeInactive),
    staleTime: 60_000,
  })
}

export function trackByKey(tracks: Track[] | undefined, key: string): Track | undefined {
  return tracks?.find((t) => t.key === key)
}
