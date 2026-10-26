/** Pure helpers for the Minimum viable day card (BRIEF §3.6). */
import type { MinimumViableDay, QuestionKind } from './types'

export const QUESTION_KINDS: readonly QuestionKind[] = ['probability', 'brainteaser', 'leetcode']

export const QUESTION_KIND_LABELS: Record<QuestionKind, string> = {
  probability: 'Probability',
  brainteaser: 'Brainteasers',
  leetcode: 'LeetCode',
}

/**
 * Copy of `questions` with `kind` set to `count` (rounded). A count of 0 or less, or a non-number,
 * removes the key so the MVD no longer requires that kind. Key order is preserved; new kinds append.
 */
export function withQuestionCount(
  questions: Record<string, number>,
  kind: string,
  count: number,
): Record<string, number> {
  const keep = Number.isFinite(count) && count > 0
  const rounded = Math.round(count)
  const entries = Object.entries(questions)
    .filter(([k]) => k !== kind || keep)
    .map(([k, v]): [string, number] => (k === kind ? [k, rounded] : [k, v]))
  if (keep && !(kind in questions)) entries.push([kind, rounded])
  return Object.fromEntries(entries)
}

/** "3 probability + 1 leetcode + all habits" — what the MVD currently asks for. */
export function mvdSummary(mvd: MinimumViableDay): string {
  const parts = Object.entries(mvd.questions)
    .filter(([, n]) => Number.isFinite(n) && n > 0)
    .map(([kind, n]) => `${n} ${kind}`)
  if (mvd.focus_minutes > 0) parts.push(`${mvd.focus_minutes} min focus`)
  if (mvd.habits_all) parts.push('all habits')
  return parts.length > 0 ? parts.join(' + ') : 'nothing required'
}
