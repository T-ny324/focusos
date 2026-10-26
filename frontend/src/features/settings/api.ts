import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { Health, ModuleInfo, PrefOut, Prefs } from './types'

export const prefKeys = {
  all: ['prefs'] as const,
  /** Same keys as app/Layout.tsx on purpose: the sidebar and the About card share one cache entry. */
  health: ['health'] as const,
  modules: ['modules'] as const,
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

/** Server version / env / LLM provider for the About card. */
export function useHealth() {
  return useQuery({
    queryKey: prefKeys.health,
    queryFn: () => api.get<Health>('/health'),
    staleTime: 30_000,
  })
}

/** Module readiness (name, milestone, implemented). Static for the life of the process. */
export function useModules() {
  return useQuery({
    queryKey: prefKeys.modules,
    queryFn: () => api.get<ModuleInfo[]>('/modules'),
    staleTime: Infinity,
  })
}
