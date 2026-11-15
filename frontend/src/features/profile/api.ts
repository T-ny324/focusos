import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, qs } from '@/lib/api'
import type {
  SnapshotCreate,
  SnapshotOut,
  SnapshotSummary,
  StatAttributeCreate,
  StatAttributeOut,
  StatAttributeUpdate,
  StatHistory,
  StatsRadar,
} from './types'

export const profileKeys = {
  all: ['profile'] as const,
  current: ['profile', 'stats', 'current'] as const,
  snapshots: (limit: number) => ['profile', 'stats', 'snapshots', limit] as const,
  snapshot: (id: number | null) => ['profile', 'stats', 'snapshot', id] as const,
  history: (key: string | null) => ['profile', 'stats', 'history', key] as const,
  attributes: (includeInactive: boolean) =>
    ['profile', 'stats', 'attributes', includeInactive] as const,
}

const SNAPSHOT_LIMIT = 100

export const fetchStatsCurrent = () => api.get<StatsRadar>('/profile/stats/current')
export const fetchSnapshots = (limit = SNAPSHOT_LIMIT) =>
  api.get<SnapshotSummary[]>(`/profile/stats/snapshots${qs({ limit })}`)
export const fetchSnapshot = (id: number) => api.get<SnapshotOut>(`/profile/stats/snapshots/${id}`)
export const fetchHistory = (key: string) =>
  api.get<StatHistory>(`/profile/stats/history${qs({ attribute_key: key })}`)
export const fetchAttributes = (includeInactive: boolean) =>
  api.get<StatAttributeOut[]>(
    `/profile/stats/attributes${qs({ include_inactive: includeInactive })}`,
  )

export function useStatsCurrent() {
  return useQuery({ queryKey: profileKeys.current, queryFn: fetchStatsCurrent, staleTime: 30_000 })
}

export function useSnapshots(limit = SNAPSHOT_LIMIT) {
  return useQuery({
    queryKey: profileKeys.snapshots(limit),
    queryFn: () => fetchSnapshots(limit),
    staleTime: 30_000,
  })
}

export function useSnapshot(id: number | null) {
  return useQuery({
    queryKey: profileKeys.snapshot(id),
    queryFn: () => fetchSnapshot(id as number),
    enabled: id !== null,
    // Snapshots are immutable.
    staleTime: Infinity,
  })
}

export function useHistory(key: string | null) {
  return useQuery({
    queryKey: profileKeys.history(key),
    queryFn: () => fetchHistory(key as string),
    enabled: key !== null,
    staleTime: 30_000,
  })
}

export function useAttributes(includeInactive = false) {
  return useQuery({
    queryKey: profileKeys.attributes(includeInactive),
    queryFn: () => fetchAttributes(includeInactive),
    staleTime: 30_000,
  })
}

function useProfileMutation<TVars, TOut>(mutationFn: (vars: TVars) => Promise<TOut>) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: profileKeys.all })
    },
  })
}

export function useCreateSnapshot() {
  return useProfileMutation((body: SnapshotCreate) =>
    api.post<SnapshotOut>('/profile/stats/snapshots', body),
  )
}

export function useCreateAttribute() {
  return useProfileMutation((body: StatAttributeCreate) =>
    api.post<StatAttributeOut>('/profile/stats/attributes', body),
  )
}

export function useUpdateAttribute() {
  return useProfileMutation(({ key, body }: { key: string; body: StatAttributeUpdate }) =>
    api.put<StatAttributeOut>(`/profile/stats/attributes/${encodeURIComponent(key)}`, body),
  )
}

export function useDeleteAttribute() {
  return useProfileMutation((key: string) =>
    api.delete<void>(`/profile/stats/attributes/${encodeURIComponent(key)}`),
  )
}
