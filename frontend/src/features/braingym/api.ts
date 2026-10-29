/** Fetchers, query keys and hooks for /api/braingym (backend/modules/braingym/router.py). */
import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { useToast } from '@/components/ui'
import { api, qs } from '@/lib/api'
import type {
  AlgorithmCreate,
  AlgorithmOut,
  ChessEntryCreate,
  ChessEntryOut,
  ChessSummary,
  CubePenalty,
  SolveCreate,
  SolveOut,
  SolveStats,
} from './types'

export const DEFAULT_EVENT = '333'

export const braingymKeys = {
  all: ['braingym'] as const,
  solves: (event: string, limit: number) => ['braingym', 'solves', event, limit] as const,
  solveStats: (event: string) => ['braingym', 'solve-stats', event] as const,
  algorithms: ['braingym', 'algorithms'] as const,
  chess: (limit: number) => ['braingym', 'chess', limit] as const,
  chessSummary: ['braingym', 'chess-summary'] as const,
}

// --- fetchers ---------------------------------------------------------------------------

export const fetchSolves = (event: string, limit: number) =>
  api.get<SolveOut[]>(`/braingym/solves${qs({ event, limit })}`)
export const fetchSolveStats = (event: string) =>
  api.get<SolveStats>(`/braingym/solves/stats${qs({ event })}`)
export const postSolve = (body: SolveCreate) => api.post<SolveOut>('/braingym/solves', body)
export const removeSolve = (id: number) => api.delete<void>(`/braingym/solves/${id}`)

export const fetchAlgorithms = () => api.get<AlgorithmOut[]>('/braingym/algorithms')
export const postAlgorithm = (body: AlgorithmCreate) =>
  api.post<AlgorithmOut>('/braingym/algorithms', body)
export const putAlgorithm = (id: number, body: AlgorithmCreate) =>
  api.put<AlgorithmOut>(`/braingym/algorithms/${id}`, body)
export const removeAlgorithm = (id: number) => api.delete<void>(`/braingym/algorithms/${id}`)

export const fetchChess = (limit: number) =>
  api.get<ChessEntryOut[]>(`/braingym/chess${qs({ limit })}`)
export const fetchChessSummary = () => api.get<ChessSummary>('/braingym/chess/summary')
export const postChess = (body: ChessEntryCreate) =>
  api.post<ChessEntryOut>('/braingym/chess', body)
export const removeChess = (id: number) => api.delete<void>(`/braingym/chess/${id}`)

// --- queries ----------------------------------------------------------------------------

export function useSolves(event: string = DEFAULT_EVENT, limit = 12) {
  return useQuery({
    queryKey: braingymKeys.solves(event, limit),
    queryFn: () => fetchSolves(event, limit),
  })
}

export function useSolveStats(event: string = DEFAULT_EVENT) {
  return useQuery({
    queryKey: braingymKeys.solveStats(event),
    queryFn: () => fetchSolveStats(event),
  })
}

export function useAlgorithms() {
  return useQuery({ queryKey: braingymKeys.algorithms, queryFn: fetchAlgorithms })
}

export function useChess(limit = 20) {
  return useQuery({ queryKey: braingymKeys.chess(limit), queryFn: () => fetchChess(limit) })
}

export function useChessSummary() {
  return useQuery({ queryKey: braingymKeys.chessSummary, queryFn: fetchChessSummary })
}

// --- mutations (invalidate this feature and the Today page) -------------------------------

function invalidateAfterChange(qc: QueryClient): void {
  void qc.invalidateQueries({ queryKey: braingymKeys.all })
  void qc.invalidateQueries({ queryKey: ['today'] })
}

export function useLogSolve() {
  const qc = useQueryClient()
  const { toastError } = useToast()
  return useMutation({
    mutationFn: (body: SolveCreate) => postSolve(body),
    onSuccess: () => invalidateAfterChange(qc),
    onError: (err) => toastError(err, 'Could not save the solve'),
  })
}

/** PATCH /braingym/solves/{id}: change the penalty of an existing solve in place. */
export function useSetPenalty() {
  const qc = useQueryClient()
  const { toastError } = useToast()
  return useMutation({
    mutationFn: ({ id, penalty }: { id: number; penalty: CubePenalty }) =>
      api.patch<SolveOut>(`/braingym/solves/${id}`, { penalty }),
    onSuccess: () => invalidateAfterChange(qc),
    onError: (err) => toastError(err, 'Could not change the penalty'),
  })
}

export function useDeleteSolve() {
  const qc = useQueryClient()
  const { toastError } = useToast()
  return useMutation({
    mutationFn: (id: number) => removeSolve(id),
    onSuccess: () => invalidateAfterChange(qc),
    onError: (err) => toastError(err, 'Could not delete the solve'),
  })
}

export function useCreateAlgorithm() {
  const qc = useQueryClient()
  const { toastError } = useToast()
  return useMutation({
    mutationFn: (body: AlgorithmCreate) => postAlgorithm(body),
    onSuccess: () => invalidateAfterChange(qc),
    onError: (err) => toastError(err, 'Could not add the algorithm'),
  })
}

export function useUpdateAlgorithm() {
  const qc = useQueryClient()
  const { toastError } = useToast()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: AlgorithmCreate }) => putAlgorithm(id, body),
    onSuccess: () => invalidateAfterChange(qc),
    onError: (err) => toastError(err, 'Could not update the algorithm'),
  })
}

export function useDeleteAlgorithm() {
  const qc = useQueryClient()
  const { toastError } = useToast()
  return useMutation({
    mutationFn: (id: number) => removeAlgorithm(id),
    onSuccess: () => invalidateAfterChange(qc),
    onError: (err) => toastError(err, 'Could not delete the algorithm'),
  })
}

export function useLogChess() {
  const qc = useQueryClient()
  const { toastError } = useToast()
  return useMutation({
    mutationFn: (body: ChessEntryCreate) => postChess(body),
    onSuccess: () => invalidateAfterChange(qc),
    onError: (err) => toastError(err, 'Could not log the chess entry'),
  })
}

export function useDeleteChess() {
  const qc = useQueryClient()
  const { toastError } = useToast()
  return useMutation({
    mutationFn: (id: number) => removeChess(id),
    onSuccess: () => invalidateAfterChange(qc),
    onError: (err) => toastError(err, 'Could not delete the entry'),
  })
}
