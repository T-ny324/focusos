/** Fetchers, query keys and hooks for /api/practice (backend/modules/practice/router.py). */
import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from '@tanstack/react-query'
import { useToast } from '@/components/ui'
import { api, qs } from '@/lib/api'
import type {
  AccuracyTrendPoint,
  QuestionCreate,
  QuestionKind,
  QuestionOut,
  QuickDefaults,
  TodayPractice,
  TopicStat,
} from './types'

export interface QuestionListParams {
  /** Inclusive day keys; '' or undefined = no bound. */
  start?: string
  end?: string
  kind?: QuestionKind
  /** 1–1000, default 200. */
  limit?: number
}

export const practiceKeys = {
  all: ['practice'] as const,
  quickDefaults: (kind: QuestionKind | null) => ['practice', 'quick-defaults', kind ?? ''] as const,
  tags: (prefix: string, kind: QuestionKind | null) =>
    ['practice', 'tags', prefix, kind ?? ''] as const,
  today: (dayKey?: string) => ['practice', 'today', dayKey ?? ''] as const,
  questions: (p: QuestionListParams) =>
    ['practice', 'questions', p.start ?? '', p.end ?? '', p.kind ?? '', p.limit ?? 200] as const,
  topics: (start?: string, end?: string) => ['practice', 'topics', start ?? '', end ?? ''] as const,
  trend: (weeks: number) => ['practice', 'trend', weeks] as const,
}

// --- fetchers ---------------------------------------------------------------------------

export function fetchQuickDefaults(kind: QuestionKind | null): Promise<QuickDefaults> {
  return api.get<QuickDefaults>(`/practice/quick-defaults${qs({ kind })}`)
}

export function fetchTags(
  prefix: string,
  kind: QuestionKind | null,
  limit = 10,
): Promise<string[]> {
  return api.get<string[]>(`/practice/tags${qs({ prefix, kind, limit })}`)
}

export function fetchToday(dayKey?: string): Promise<TodayPractice> {
  return api.get<TodayPractice>(`/practice/today${qs({ day_key: dayKey })}`)
}

export function fetchQuestions(p: QuestionListParams): Promise<QuestionOut[]> {
  return api.get<QuestionOut[]>(
    `/practice/questions${qs({ start: p.start, end: p.end, kind: p.kind, limit: p.limit })}`,
  )
}

export function fetchTopicStats(start?: string, end?: string): Promise<TopicStat[]> {
  return api.get<TopicStat[]>(`/practice/topics${qs({ start, end })}`)
}

export function fetchTrend(weeks: number): Promise<AccuracyTrendPoint[]> {
  return api.get<AccuracyTrendPoint[]>(`/practice/trend${qs({ weeks })}`)
}

export function logQuestion(body: QuestionCreate): Promise<QuestionOut> {
  return api.post<QuestionOut>('/practice/questions', body)
}

export function updateQuestion(id: number, body: QuestionCreate): Promise<QuestionOut> {
  return api.put<QuestionOut>(`/practice/questions/${id}`, body)
}

export function deleteQuestion(id: number): Promise<void> {
  return api.delete<void>(`/practice/questions/${id}`)
}

// --- queries ----------------------------------------------------------------------------

export function useQuickDefaults(kind: QuestionKind | null) {
  return useQuery({
    queryKey: practiceKeys.quickDefaults(kind),
    queryFn: () => fetchQuickDefaults(kind),
    staleTime: 30_000,
  })
}

/** Tag autocomplete; `prefix` should already be normalised. Disabled while the prefix is empty. */
export function useTagSuggestions(prefix: string, kind: QuestionKind | null) {
  return useQuery({
    queryKey: practiceKeys.tags(prefix, kind),
    queryFn: () => fetchTags(prefix, kind),
    enabled: prefix.length > 0,
    placeholderData: keepPreviousData,
    staleTime: 10_000,
  })
}

/** Today's counts (server day key when `dayKey` is omitted). Exported for the Today page. */
export function usePracticeToday(dayKey?: string) {
  return useQuery({
    queryKey: practiceKeys.today(dayKey),
    queryFn: () => fetchToday(dayKey),
  })
}

export function useQuestions(p: QuestionListParams) {
  return useQuery({
    queryKey: practiceKeys.questions(p),
    queryFn: () => fetchQuestions(p),
  })
}

export function useTopicStats(start?: string, end?: string) {
  return useQuery({
    queryKey: practiceKeys.topics(start, end),
    queryFn: () => fetchTopicStats(start, end),
    staleTime: 30_000,
  })
}

export function useTrend(weeks: number) {
  return useQuery({
    queryKey: practiceKeys.trend(weeks),
    queryFn: () => fetchTrend(weeks),
    staleTime: 30_000,
  })
}

// --- mutations (invalidate this feature and the Today page) -------------------------------

function invalidateAfterChange(qc: QueryClient): void {
  void qc.invalidateQueries({ queryKey: practiceKeys.all })
  void qc.invalidateQueries({ queryKey: ['today'] })
}

export function useLogQuestion() {
  const qc = useQueryClient()
  const { toastError } = useToast()
  return useMutation({
    mutationFn: (body: QuestionCreate) => logQuestion(body),
    onSuccess: () => invalidateAfterChange(qc),
    onError: (err) => toastError(err, 'Could not log the question'),
  })
}

export function useUpdateQuestion() {
  const qc = useQueryClient()
  const { toastError } = useToast()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: QuestionCreate }) => updateQuestion(id, body),
    onSuccess: () => invalidateAfterChange(qc),
    onError: (err) => toastError(err, 'Could not update the question'),
  })
}

export function useDeleteQuestion() {
  const qc = useQueryClient()
  const { toastError } = useToast()
  return useMutation({
    mutationFn: (id: number) => deleteQuestion(id),
    onSuccess: () => invalidateAfterChange(qc),
    onError: (err) => toastError(err, 'Could not delete the question'),
  })
}
