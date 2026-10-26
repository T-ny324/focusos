/** Pure helpers for the morning plan / shutdown rituals. No React, no fetch — unit-tested in node. */

export const RATING_LABELS = ['wasted', 'meh', 'ok', 'good', 'excellent'] as const

/** The form always holds exactly three slots; missing entries are ''. */
export type Top3Slots = [string, string, string]

function isRating(n: number | null | undefined): n is number {
  return typeof n === 'number' && Number.isInteger(n) && n >= 1 && n <= 5
}

/** Trim every entry, drop blanks, keep order, cap at 3 (what the server does to the request). */
export function cleanTop3(values: readonly string[]): string[] {
  return values
    .map((v) => v.trim())
    .filter((v) => v.length > 0)
    .slice(0, 3)
}

/** Pad (or cut) a saved list to the three form slots. */
export function padTop3(values: readonly string[]): Top3Slots {
  return [values[0] ?? '', values[1] ?? '', values[2] ?? '']
}

/** 1 → 'wasted' … 5 → 'excellent'; anything else → ''. */
export function ratingLabel(n: number | null | undefined): string {
  return isRating(n) ? RATING_LABELS[n - 1] : ''
}

/** 3 → '●●●○○'. null / out of range → '' (never a fake zero). */
export function ratingDots(n: number | null | undefined): string {
  return isRating(n) ? '●'.repeat(n) + '○'.repeat(5 - n) : ''
}

/** ISO timestamp → local 'HH:MM'; '' when unparseable. */
export function formatTimeOfDay(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}
