/** Fetchers, query keys and hooks for /api/planner. Mutations invalidate ['planner'], ['today'] and
 * ['focus'] (starting a block creates a session). Errors surface through the toast verbatim. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useToast } from '@/components/ui/useToast'
import { api, ApiError, qs } from '@/lib/api'
import type {
  BlockMove,
  BlockOut,
  DayBlockOut,
  BlockUpdate,
  CarryOverRequest,
  CarryOverResult,
  DayPlanView,
  MoveResult,
  GenerateRequest,
  GenerateResult,
  CompletionStats,
  MvdStatus,
  NextBlock,
  PlanOut,
  PlanSave,
  SkipRequest,
  SmallestNextAction,
  PlanCopyRequest,
} from './types'

export const plannerKeys = {
  all: ['planner'] as const,
  plan: (dayKey?: string) => ['planner', 'plan', dayKey ?? null] as const,
  day: (dayKey?: string) => ['planner', 'day', dayKey ?? null] as const,
  next: (dayKey?: string) => ['planner', 'next', dayKey ?? null] as const,
  mvd: (dayKey?: string) => ['planner', 'mvd', dayKey ?? null] as const,
  stats: (start?: string, end?: string) =>
    ['planner', 'stats', start ?? null, end ?? null] as const,
}

export function fetchPlan(dayKey?: string): Promise<PlanOut | null> {
  return api.get<PlanOut | null>(`/planner/plan${qs({ day_key: dayKey })}`)
}

export function fetchNextBlock(dayKey?: string): Promise<NextBlock> {
  return api.get<NextBlock>(`/planner/next${qs({ day_key: dayKey })}`)
}

export function fetchMvd(dayKey?: string): Promise<MvdStatus> {
  return api.get<MvdStatus>(`/planner/mvd${qs({ day_key: dayKey })}`)
}

export function fetchStats(start?: string, end?: string): Promise<CompletionStats> {
  return api.get<CompletionStats>(`/planner/stats${qs({ start, end })}`)
}

export function fetchDay(dayKey?: string): Promise<DayPlanView> {
  return api.get<DayPlanView>(`/planner/day${qs({ day_key: dayKey })}`)
}

/** The Today view's day plan. Re-polled every minute so `current_block_id` stays fresh. */
export function useDayView(dayKey?: string, enabled = true) {
  return useQuery({
    queryKey: plannerKeys.day(dayKey),
    queryFn: () => fetchDay(dayKey),
    refetchInterval: 60_000,
    refetchOnWindowFocus: true,
    enabled,
  })
}

export function usePlan(dayKey?: string) {
  return useQuery({ queryKey: plannerKeys.plan(dayKey), queryFn: () => fetchPlan(dayKey) })
}

/** The "Start next block" target. Re-polled every minute: `starts_in_minutes` is time-relative. */
export function useNextBlock(dayKey?: string) {
  return useQuery({
    queryKey: plannerKeys.next(dayKey),
    queryFn: () => fetchNextBlock(dayKey),
    refetchInterval: 60_000,
    refetchOnWindowFocus: true,
  })
}

export function useMvdStatus(dayKey?: string) {
  return useQuery({ queryKey: plannerKeys.mvd(dayKey), queryFn: () => fetchMvd(dayKey) })
}

export function useCompletionStats(start?: string, end?: string) {
  return useQuery({
    queryKey: plannerKeys.stats(start, end),
    queryFn: () => fetchStats(start, end),
  })
}

function isApiStatus(err: unknown, status: number): boolean {
  return err instanceof ApiError && err.status === status
}

function usePlannerMutation<TVars, TOut>(
  mutationFn: (vars: TVars) => Promise<TOut>,
  errorFallback: string,
  options: { quietStatus?: number } = {},
) {
  const qc = useQueryClient()
  const { toastError } = useToast()
  return useMutation({
    mutationFn,
    onError: (err) => {
      if (options.quietStatus !== undefined && isApiStatus(err, options.quietStatus)) return
      toastError(err, errorFallback)
    },
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: plannerKeys.all })
      void qc.invalidateQueries({ queryKey: ['today'] })
      void qc.invalidateQueries({ queryKey: ['focus'] })
    },
  })
}

export function useSavePlan() {
  return usePlannerMutation(
    (body: PlanSave) => api.put<PlanOut>('/planner/plan', body),
    'Could not save the plan',
  )
}

export function useCopyPlan() {
  return usePlannerMutation(
    (body: PlanCopyRequest) => api.post<PlanOut>('/planner/plan/copy', body),
    'Could not copy the plan',
  )
}

export function useDeletePlan() {
  return usePlannerMutation(
    (dayKey: string) => api.delete<void>(`/planner/plan${qs({ day_key: dayKey })}`),
    'Could not delete the plan',
  )
}

export function useStartBlock() {
  return usePlannerMutation(
    (id: number) => api.post<BlockOut>(`/planner/blocks/${id}/start`),
    'Could not start the block',
  )
}

export function useSkipBlock() {
  return usePlannerMutation(
    ({ id, body }: { id: number; body: SkipRequest }) =>
      api.post<BlockOut>(`/planner/blocks/${id}/skip`, body),
    'Could not skip the block',
  )
}

/** Returns the NEW block (the stuck one is left as it was). */
export function useSmallestAction() {
  return usePlannerMutation(
    ({ id, body }: { id: number; body: SmallestNextAction }) =>
      api.post<BlockOut>(`/planner/blocks/${id}/smallest`, body),
    'Could not add the 2-minute block',
  )
}

/** Rule-based draft. 409 is not toasted here: callers decide (replace confirm vs. server message);
 * see `useDraftFlow`. */
export function useGenerateDraft() {
  return usePlannerMutation(
    (body: GenerateRequest) => api.post<GenerateResult>('/planner/generate', body),
    'Could not generate a draft',
    { quietStatus: 409 },
  )
}

/** Edit one block in place (status, notes, times, links). 409s (overlap, running session) toast. */
export function useUpdateBlock() {
  return usePlannerMutation(
    ({ id, body }: { id: number; body: BlockUpdate }) =>
      api.patch<DayBlockOut>(`/planner/blocks/${id}`, body),
    'Could not update the block',
  )
}

/** Copy a block to another day and mark the original moved. */
export function useMoveBlock() {
  return usePlannerMutation(
    ({ id, body }: { id: number; body: BlockMove }) =>
      api.post<MoveResult>(`/planner/blocks/${id}/move`, body),
    'Could not move the block',
  )
}

export function useCarryOver() {
  return usePlannerMutation(
    (body: CarryOverRequest) => api.post<CarryOverResult>('/planner/day/carry-over', body),
    'Could not carry over the day',
  )
}
