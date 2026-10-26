/** Display constants for the practice feature (pure: safe to import from tests). */
import type { QuestionKind, QuestionOutcome } from './types'

export const KINDS: readonly QuestionKind[] = ['probability', 'brainteaser', 'leetcode']

export const KIND_LABELS: Record<QuestionKind, string> = {
  probability: 'Probability',
  brainteaser: 'Brainteaser',
  leetcode: 'LeetCode',
}

export const KIND_SHORT: Record<QuestionKind, string> = {
  probability: 'prob',
  brainteaser: 'teaser',
  leetcode: 'LC',
}

/**
 * Series colours for the trend chart: the tier tokens from src/index.css (--color-tier1/2/3),
 * as hex because SVG strokes can't reliably read CSS variables. Fixed order, never cycled.
 */
export const KIND_COLORS: Record<QuestionKind, string> = {
  probability: '#f97316',
  brainteaser: '#3b82f6',
  leetcode: '#22c55e',
}

export const OUTCOMES: readonly QuestionOutcome[] = ['solved', 'failed', 'hint']

export const OUTCOME_LABELS: Record<QuestionOutcome, string> = {
  solved: 'Solved',
  failed: 'Failed',
  hint: 'Hint',
}

/** Status colours (text tokens) — solved ok, failed bad, hint warn. */
export const OUTCOME_CLASS: Record<QuestionOutcome, string> = {
  solved: 'text-ok',
  failed: 'text-bad',
  hint: 'text-warn',
}

/** Registry combos (alt+letter). On a Mac the form also matches by key code, see QuickLogForm. */
export const OUTCOME_HOTKEYS: Record<QuestionOutcome, string> = {
  solved: 'alt+s',
  failed: 'alt+f',
  hint: 'alt+h',
}

export const LANGUAGES: readonly string[] = ['C++', 'Python']
export const DEFAULT_LANGUAGE = 'C++'

export const DIFFICULTIES: readonly number[] = [1, 2, 3, 4, 5]
export const DEFAULT_DIFFICULTY = 3

/** Weak-topics window and trend length, in weeks. */
export const TOPIC_WINDOW_WEEKS = 8
export const TREND_WEEKS = 12
