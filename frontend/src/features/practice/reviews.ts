/** Pure helpers for review mode (safe to import from tests). */
import type { ReviewResult } from './types'

export const REVIEW_RESULTS: readonly ReviewResult[] = ['again', 'hard', 'good', 'easy']

export const REVIEW_KEYS: Record<ReviewResult, string> = {
  again: '1',
  hard: '2',
  good: '3',
  easy: '4',
}

/** '1'–'4' and Enter (= good) map to a result; anything else is null. */
export function resultForKey(key: string): ReviewResult | null {
  switch (key) {
    case '1':
      return 'again'
    case '2':
      return 'hard'
    case '3':
    case 'enter':
    case 'Enter':
      return 'good'
    case '4':
      return 'easy'
    default:
      return null
  }
}

/** Interval in days as "1 d", "6 d", "3 w", "2 mo". */
export function formatInterval(days: number): string {
  const d = Math.max(0, Math.round(days))
  if (d < 7) return `${d} d`
  if (d < 60) return `${Math.round(d / 7)} w`
  return `${Math.round(d / 30)} mo`
}

/** 0-based `index` of `total` → "3 of 12 due". */
export function queueProgress(index: number, total: number): string {
  if (total <= 0) return 'Nothing due'
  return `${Math.min(Math.max(index, 0) + 1, total)} of ${total} due`
}
