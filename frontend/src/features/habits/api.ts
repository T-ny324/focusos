/** Fetchers, query keys and mutations for /api/habits. Every mutation invalidates ['habits'] and
 * ['today'] (today's numbers change) and reports failures through the toast. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useToast } from '@/components/ui/useToast'
import { api, qs } from '@/lib/api'
import { applyCheck, replaceTodayItem } from './model'
import type {
  HabitCreate,
  HabitHeatmap,
  HabitOut,
  HabitTodayItem,
  HabitUpdate,
  HabitsToday,
  StreakInfo,
} from './types'

export const habitKeys = {
  all: ['habits'] as const,
  list: (includeInactive = false) => ['habits', 'list', includeInactive] as const,
  today: (dayKey?: string) => ['habits', 'today', dayKey ?? null] as const,
  streaks: ['habits', 'streaks'] as const,
  heatmap: (id: number, weeks: number) => ['habits', 'heatmap', id, weeks] as const,
}

// --- fetchers -----------------------------------------------------------------------------------

export function fetchHabits(includeInactive = false): Promise<HabitOut[]> {
  return api.get<HabitOut[]>(`/habits${qs({ include_inactive: includeInactive || undefined })}`)
}

export function fetchHabitsToday(dayKey?: string): Promise<HabitsToday> {
  return api.get<HabitsToday>(`/habits/today${qs({ day_key: dayKey })}`)
}

export function fetchStreaks(): Promise<StreakInfo[]> {
  return api.get<StreakInfo[]>('/habits/streaks')
}

export function fetchHeatmap(id: number, weeks = 26): Promise<HabitHeatmap> {
  return api.get<HabitHeatmap>(`/habits/${id}/heatmap${qs({ weeks })}`)
}

export function createHabit(body: HabitCreate): Promise<HabitOut> {
  return api.post<HabitOut>('/habits', body)
}

export function updateHabit(id: number, body: HabitUpdate): Promise<HabitOut> {
  return api.patch<HabitOut>(`/habits/${id}`, body)
}

/** Archive (soft delete); 204. */
export function archiveHabit(id: number): Promise<void> {
  return api.delete<void>(`/habits/${id}`)
}

export function checkHabit(id: number, dayKey?: string): Promise<HabitTodayItem> {
  return api.post<HabitTodayItem>(`/habits/${id}/check`, dayKey ? { day_key: dayKey } : undefined)
}

export function uncheckHabit(id: number, dayKey?: string): Promise<HabitTodayItem> {
  return api.delete<HabitTodayItem>(`/habits/${id}/check${qs({ day_key: dayKey })}`)
}

// --- queries ------------------------------------------------------------------------------------

/** Active habits with today's checked state, streak and never-miss-twice flags. */
export function useHabitsToday(dayKey?: string) {
  return useQuery({
    queryKey: habitKeys.today(dayKey),
    queryFn: () => fetchHabitsToday(dayKey),
  })
}

export function useHabits(includeInactive = false) {
  return useQuery({
    queryKey: habitKeys.list(includeInactive),
    queryFn: () => fetchHabits(includeInactive),
  })
}

export function useStreaks() {
  return useQuery({ queryKey: habitKeys.streaks, queryFn: fetchStreaks })
}

/** `enabled: false` defers the fetch (the phone's folded habit cards load theirs when opened). */
export function useHabitHeatmap(id: number, weeks = 26, enabled = true) {
  return useQuery({
    queryKey: habitKeys.heatmap(id, weeks),
    queryFn: () => fetchHeatmap(id, weeks),
    enabled,
    staleTime: 30_000,
  })
}

// --- mutations ----------------------------------------------------------------------------------

function useInvalidateHabits() {
  const queryClient = useQueryClient()
  return () => {
    void queryClient.invalidateQueries({ queryKey: habitKeys.all })
    void queryClient.invalidateQueries({ queryKey: ['today'] })
  }
}

export function useCreateHabit() {
  const invalidate = useInvalidateHabits()
  const { toastError } = useToast()
  return useMutation({
    mutationFn: (body: HabitCreate) => createHabit(body),
    onSuccess: invalidate,
    onError: (err) => toastError(err, 'Could not add the habit'),
  })
}

export function useUpdateHabit() {
  const invalidate = useInvalidateHabits()
  const { toastError } = useToast()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: HabitUpdate }) => updateHabit(id, body),
    onSuccess: invalidate,
    onError: (err) => toastError(err, 'Could not update the habit'),
  })
}

export function useArchiveHabit() {
  const invalidate = useInvalidateHabits()
  const { toastError } = useToast()
  return useMutation({
    mutationFn: (id: number) => archiveHabit(id),
    onSuccess: invalidate,
    onError: (err) => toastError(err, 'Could not archive the habit'),
  })
}

/**
 * Check (POST) or uncheck (DELETE) one habit for `dayKey` (default today). Optimistic: the row
 * flips immediately, the server's row replaces it on success, and the cache is rolled back on error.
 */
export function useToggleCheck(dayKey?: string) {
  const queryClient = useQueryClient()
  const invalidate = useInvalidateHabits()
  const { toastError } = useToast()
  const key = habitKeys.today(dayKey)
  return useMutation({
    mutationFn: ({ id, checked }: { id: number; checked: boolean }) =>
      checked ? checkHabit(id, dayKey) : uncheckHabit(id, dayKey),
    onMutate: async ({ id, checked }) => {
      await queryClient.cancelQueries({ queryKey: key })
      const previous = queryClient.getQueryData<HabitsToday>(key)
      if (previous) queryClient.setQueryData<HabitsToday>(key, applyCheck(previous, id, checked))
      return { previous }
    },
    onSuccess: (item) => {
      const current = queryClient.getQueryData<HabitsToday>(key)
      if (current) queryClient.setQueryData<HabitsToday>(key, replaceTodayItem(current, item))
    },
    onError: (err, _vars, context) => {
      if (context?.previous) queryClient.setQueryData(key, context.previous)
      toastError(err, 'Could not update the habit')
    },
    onSettled: invalidate,
  })
}
