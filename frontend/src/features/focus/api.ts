import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useToast } from '@/components/ui'
import { api, qs } from '@/lib/api'
import type {
  DistractionCreate,
  DistractionOut,
  SessionFinish,
  SessionOut,
  SessionStart,
  SessionUpdate,
  TodaySummary,
} from './types'

export const focusKeys = {
  all: ['focus'] as const,
  current: ['focus', 'current'] as const,
  today: (dayKey?: string) => ['focus', 'today', dayKey ?? 'today'] as const,
  sessions: (dayKey?: string) => ['focus', 'sessions', dayKey ?? 'today'] as const,
}

export function fetchCurrentSession(): Promise<SessionOut | null> {
  return api.get<SessionOut | null>('/sessions/current')
}

export function fetchTodaySummary(dayKey?: string): Promise<TodaySummary> {
  return api.get<TodaySummary>(`/sessions/today${qs({ day_key: dayKey })}`)
}

/** Every session (any state) of one day; defaults to today. */
export function fetchSessions(dayKey?: string): Promise<SessionOut[]> {
  return api.get<SessionOut[]>(`/sessions${qs({ start: dayKey, end: dayKey })}`)
}

/** The running/paused session or null. Polled every 30 s and on window focus: the server owns the clock. */
export function useCurrentSession() {
  return useQuery({
    queryKey: focusKeys.current,
    queryFn: fetchCurrentSession,
    refetchInterval: 30_000,
    refetchOnWindowFocus: true,
  })
}

export function useTodaySummary(dayKey?: string) {
  return useQuery({ queryKey: focusKeys.today(dayKey), queryFn: () => fetchTodaySummary(dayKey) })
}

export function useSessionsToday(dayKey?: string) {
  return useQuery({ queryKey: focusKeys.sessions(dayKey), queryFn: () => fetchSessions(dayKey) })
}

/** Every focus mutation changes today's numbers: refresh this feature's queries and the Today page's. */
function useFocusMutationEffects() {
  const qc = useQueryClient()
  const { toastError } = useToast()
  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: focusKeys.all })
    void qc.invalidateQueries({ queryKey: ['today'] })
  }
  const setCurrent = (session: SessionOut | null) =>
    qc.setQueryData<SessionOut | null>(focusKeys.current, session)
  return { qc, invalidate, setCurrent, toastError }
}

export function useStartSession() {
  const { invalidate, setCurrent, toastError } = useFocusMutationEffects()
  return useMutation({
    mutationFn: (body: SessionStart) => api.post<SessionOut>('/sessions', body),
    onSuccess: (session) => setCurrent(session),
    onError: (err) => toastError(err, 'Could not start the session'),
    onSettled: invalidate,
  })
}

export function usePauseSession() {
  const { invalidate, setCurrent, toastError } = useFocusMutationEffects()
  return useMutation({
    mutationFn: (id: number) => api.post<SessionOut>(`/sessions/${id}/pause`),
    onSuccess: (session) => setCurrent(session),
    onError: (err) => toastError(err, 'Could not pause'),
    onSettled: invalidate,
  })
}

export function useResumeSession() {
  const { invalidate, setCurrent, toastError } = useFocusMutationEffects()
  return useMutation({
    mutationFn: (id: number) => api.post<SessionOut>(`/sessions/${id}/resume`),
    onSuccess: (session) => setCurrent(session),
    onError: (err) => toastError(err, 'Could not resume'),
    onSettled: invalidate,
  })
}

/** Intention/notes edit, any state. */
export function useUpdateSession() {
  const { qc, invalidate, toastError } = useFocusMutationEffects()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: SessionUpdate }) =>
      api.patch<SessionOut>(`/sessions/${id}`, body),
    onSuccess: (session) =>
      qc.setQueryData<SessionOut | null>(focusKeys.current, (prev) =>
        prev && prev.id === session.id ? session : prev,
      ),
    onError: (err) => toastError(err, 'Could not save'),
    onSettled: invalidate,
  })
}

/** Without `session_id` posts to /sessions/current/distractions (404 → "no running or paused session"). */
export function useLogDistraction() {
  const { qc, invalidate, toastError } = useFocusMutationEffects()
  return useMutation({
    mutationFn: ({ session_id, note }: DistractionCreate & { session_id?: number }) =>
      api.post<DistractionOut>(
        session_id === undefined
          ? '/sessions/current/distractions'
          : `/sessions/${session_id}/distractions`,
        { note } satisfies DistractionCreate,
      ),
    onSuccess: (distraction) =>
      qc.setQueryData<SessionOut | null>(focusKeys.current, (prev) =>
        prev && prev.id === distraction.session_id
          ? { ...prev, distractions: [...prev.distractions, distraction] }
          : prev,
      ),
    onError: (err) => toastError(err, 'Could not log the distraction'),
    onSettled: invalidate,
  })
}

export function useFinishSession() {
  const { invalidate, setCurrent, toastError } = useFocusMutationEffects()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: SessionFinish }) =>
      api.post<SessionOut>(`/sessions/${id}/finish`, body),
    onSuccess: () => setCurrent(null),
    onError: (err) => toastError(err, 'Could not finish the session'),
    onSettled: invalidate,
  })
}
