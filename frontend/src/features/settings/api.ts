import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { PrefOut, Prefs } from './types'

export const prefKeys = {
  all: ['prefs'] as const,
}

/** All preferences as one object. Seed guarantees every key in `Prefs` exists. */
export function usePrefs() {
  return useQuery({
    queryKey: prefKeys.all,
    queryFn: () => api.get<Prefs>('/prefs'),
    staleTime: 60_000,
  })
}

/** One typed change: `{ key: 'wake_time', value: '07:30' }`. */
export type PrefChange = { [K in keyof Prefs]: { key: K; value: Prefs[K] } }[keyof Prefs]

export function useSetPref() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (change: PrefChange) =>
      api.put<PrefOut>(`/prefs/${change.key}`, { value: change.value }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: prefKeys.all })
      void qc.invalidateQueries({ queryKey: ['today'] })
    },
  })
}
