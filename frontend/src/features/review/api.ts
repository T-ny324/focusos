import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useToast } from '@/components/ui'
import { api, qs } from '@/lib/api'
import type { DayReviewOut, MorningPlanRequest, ShutdownRequest } from './types'

export const reviewKeys = {
  all: ['review'] as const,
  /** `dayKey` undefined → the server's "today" (04:00 rollover). */
  day: (dayKey?: string) => ['review', 'day', dayKey ?? 'today'] as const,
  recent: (days: number) => ['review', 'recent', days] as const,
}

export function fetchDayReview(dayKey?: string): Promise<DayReviewOut> {
  return api.get<DayReviewOut>(`/review/day${qs({ day_key: dayKey })}`)
}

export function fetchRecentReviews(days = 14): Promise<DayReviewOut[]> {
  return api.get<DayReviewOut[]>(`/review/recent${qs({ days })}`)
}

export function postMorningPlan(body: MorningPlanRequest, dayKey?: string): Promise<DayReviewOut> {
  return api.post<DayReviewOut>(`/review/day/morning${qs({ day_key: dayKey })}`, body)
}

export function postShutdown(body: ShutdownRequest, dayKey?: string): Promise<DayReviewOut> {
  return api.post<DayReviewOut>(`/review/day/shutdown${qs({ day_key: dayKey })}`, body)
}

/** The ritual row for today (or `dayKey`). Get-or-create on the server, so it always resolves. */
export function useDayReview(dayKey?: string) {
  return useQuery({
    queryKey: reviewKeys.day(dayKey),
    queryFn: () => fetchDayReview(dayKey),
  })
}

/** Existing rows in the last `days` days ending today, newest first (no gap filling). */
export function useRecentReviews(days = 14) {
  return useQuery({
    queryKey: reviewKeys.recent(days),
    queryFn: () => fetchRecentReviews(days),
  })
}

/** Shared success/error wiring: seed the day cache, then invalidate review + Today. */
function useRitualMutation<TBody>(
  dayKey: string | undefined,
  post: (body: TBody, dayKey?: string) => Promise<DayReviewOut>,
  errorFallback: string,
) {
  const qc = useQueryClient()
  const { toastError } = useToast()
  return useMutation({
    mutationFn: (body: TBody) => post(body, dayKey),
    onSuccess: (data) => {
      qc.setQueryData(reviewKeys.day(dayKey), data)
      if (dayKey === undefined) qc.setQueryData(reviewKeys.day(data.day_key), data)
      void qc.invalidateQueries({ queryKey: reviewKeys.all })
      void qc.invalidateQueries({ queryKey: ['today'] })
    },
    onError: (err) => toastError(err, errorFallback),
  })
}

export function useMorningPlan(dayKey?: string) {
  return useRitualMutation<MorningPlanRequest>(
    dayKey,
    postMorningPlan,
    'Could not save the morning plan',
  )
}

export function useShutdown(dayKey?: string) {
  return useRitualMutation<ShutdownRequest>(dayKey, postShutdown, 'Could not save the shutdown')
}
