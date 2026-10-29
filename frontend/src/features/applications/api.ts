/** Fetchers, query keys and hooks for /api/applications (backend/modules/applications/router.py). */
import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { useToast } from '@/components/ui'
import { api, qs } from '@/lib/api'
import type {
  ApplicationCreate,
  ApplicationOut,
  ApplicationStage,
  ApplicationUpdate,
  PipelineSummary,
} from './types'

export const applicationKeys = {
  all: ['applications'] as const,
  list: (stage?: ApplicationStage, activeOnly?: boolean) =>
    ['applications', 'list', stage ?? '', activeOnly ?? true] as const,
  detail: (id: number) => ['applications', 'detail', id] as const,
  summary: (dayKey?: string) => ['applications', 'summary', dayKey ?? ''] as const,
  deadlines: (days?: number) => ['applications', 'deadlines', days ?? 7] as const,
}

export function fetchApplications(
  stage?: ApplicationStage,
  activeOnly?: boolean,
): Promise<ApplicationOut[]> {
  return api.get<ApplicationOut[]>(`/applications${qs({ stage, active_only: activeOnly })}`)
}

/** `activeOnly` defaults to true on the server; pass false for "All" or a terminal-stage filter. */
export function useApplications(stage?: ApplicationStage, activeOnly?: boolean) {
  return useQuery({
    queryKey: applicationKeys.list(stage, activeOnly),
    queryFn: () => fetchApplications(stage, activeOnly),
  })
}

export function useApplication(id: number | null) {
  return useQuery({
    queryKey: applicationKeys.detail(id ?? -1),
    queryFn: () => api.get<ApplicationOut>(`/applications/${id}`),
    enabled: id !== null,
  })
}

/** Server day when `dayKey` is omitted. Exported for the Today page. */
export function usePipelineSummary(dayKey?: string) {
  return useQuery({
    queryKey: applicationKeys.summary(dayKey),
    queryFn: () => api.get<PipelineSummary>(`/applications/summary${qs({ day_key: dayKey })}`),
  })
}

export function useDeadlines(days?: number) {
  return useQuery({
    queryKey: applicationKeys.deadlines(days),
    queryFn: () => api.get<ApplicationOut[]>(`/applications/deadlines${qs({ days })}`),
  })
}

function invalidateAfterChange(qc: QueryClient): void {
  void qc.invalidateQueries({ queryKey: applicationKeys.all })
  void qc.invalidateQueries({ queryKey: ['today'] })
}

export function useCreateApplication() {
  const qc = useQueryClient()
  const { toastError } = useToast()
  return useMutation({
    mutationFn: (body: ApplicationCreate) => api.post<ApplicationOut>('/applications', body),
    onSuccess: () => invalidateAfterChange(qc),
    onError: (err) => toastError(err, 'Could not add the application'),
  })
}

export function useUpdateApplication() {
  const qc = useQueryClient()
  const { toastError } = useToast()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: ApplicationUpdate }) =>
      api.patch<ApplicationOut>(`/applications/${id}`, body),
    onSuccess: () => invalidateAfterChange(qc),
    onError: (err) => toastError(err, 'Could not update the application'),
  })
}

export function useDeleteApplication() {
  const qc = useQueryClient()
  const { toastError } = useToast()
  return useMutation({
    mutationFn: (id: number) => api.delete<void>(`/applications/${id}`),
    onSuccess: () => invalidateAfterChange(qc),
    onError: (err) => toastError(err, 'Could not delete the application'),
  })
}
