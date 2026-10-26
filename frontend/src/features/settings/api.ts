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

export function useSetPref() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: <K extends keyof Prefs>({ key, value }: { key: K; value: Prefs[K] }) =>
      api.put<PrefOut<Prefs[K]>>(`/prefs/${key}`, { value }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: prefKeys.all })
      void qc.invalidateQueries({ queryKey: ['today'] })
    },
  })
}
