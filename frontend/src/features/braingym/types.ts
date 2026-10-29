/** Mirrors backend/modules/braingym/schemas.py field-for-field. */

export type CubePenalty = 'none' | '+2' | 'dnf'
export type ChessEntryKind = 'game' | 'puzzles' | 'study'
export type ChessResult = 'win' | 'loss' | 'draw'

export interface SolveCreate {
  time_ms: number
  penalty?: CubePenalty
  scramble?: string | null
  event?: string
  notes?: string | null
}

export interface SolveOut {
  id: number
  time_ms: number
  penalty: CubePenalty
  /** null for DNF */
  effective_ms: number | null
  scramble: string | null
  event: string
  notes: string | null
  solved_at: string
  day_key: string
}

export interface SolveStats {
  event: string
  count: number
  best_ms: number | null
  mean_ms: number | null
  ao5_ms: number | null
  ao12_ms: number | null
  ao100_ms: number | null
  today_count: number
  best_ao5_ms: number | null
  best_ao12_ms: number | null
  /** Solves with a DNF penalty (optional until the backend sends it). */
  dnf_count: number
}

export interface AlgorithmCreate {
  name: string
  /** OLL / PLL / F2L / other */
  group: string
  notation: string
  learned: boolean
  notes: string | null
}

export interface AlgorithmOut {
  id: number
  name: string
  group: string
  notation: string
  learned: boolean
  notes: string | null
  learned_at: string | null
}

export interface ChessEntryCreate {
  kind: ChessEntryKind
  result?: string | null
  color?: string | null
  opening?: string | null
  time_control?: string | null
  puzzles_count?: number | null
  rating?: number | null
  minutes?: number
  url?: string | null
  notes?: string | null
}

export interface ChessEntryOut {
  id: number
  kind: ChessEntryKind
  result: string | null
  color: string | null
  opening: string | null
  time_control: string | null
  puzzles_count: number | null
  rating: number | null
  minutes: number
  url: string | null
  notes: string | null
  logged_at: string
  day_key: string
}

export interface ChessSummary {
  games: number
  wins: number
  losses: number
  draws: number
  win_rate: number | null
  puzzles_total: number
  latest_rating: number | null
  openings_studied: string[]
  minutes_total: number
}
