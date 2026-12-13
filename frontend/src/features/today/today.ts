import type { MvdStatus } from '@/features/planner'
import type { Track } from '@/features/tracks'
import { DEFAULT_ROLLOVER_HOUR, formatMinutes, parseHHMM } from '@/lib/time'

export interface TrackMinutesLike {
  track_key: string
  minutes: number
}

export interface StreakItemLike {
  habit: { name: string; cadence?: string; target_per_week?: number }
  streak: number
  never_miss_twice_warning: boolean
}

export type StreakUnit = 'd' | 'w'

export interface StreakSummary {
  active: number
  total: number
  /** Longest current streak. Daily habits count days; weekly-target habits count weeks, so the
   *  two are never ranked against each other: daily wins when any daily streak exists. */
  longest: { name: string; streak: number; unit: StreakUnit } | null
  warning: boolean
}

export function streakUnit(habit: StreakItemLike['habit']): StreakUnit {
  const daily = (habit.cadence ?? 'daily') === 'daily' && (habit.target_per_week ?? 7) === 7
  return daily ? 'd' : 'w'
}

/** Minutes of today's focus spent in tracks of the given tier (unknown tracks count for nothing). */
export function tierMinutes(
  byTrack: readonly TrackMinutesLike[],
  tracks: readonly Pick<Track, 'key' | 'tier'>[],
  tier: number,
): number {
  const tierOf = new Map(tracks.map((t) => [t.key, t.tier]))
  return byTrack.reduce((sum, b) => (tierOf.get(b.track_key) === tier ? sum + b.minutes : sum), 0)
}

/** Whole-number percentage; 0 when total is not positive. */
export function sharePct(part: number, total: number): number {
  if (total <= 0) return 0
  return Math.round((part / total) * 100)
}

export function streakSummary(items: readonly StreakItemLike[]): StreakSummary {
  let longest: StreakSummary['longest'] = null
  let active = 0
  let warning = false
  for (const it of items) {
    if (it.streak >= 1) active += 1
    if (it.never_miss_twice_warning) warning = true
    if (it.streak < 1) continue
    const unit = streakUnit(it.habit)
    const better =
      longest === null ||
      (unit === 'd' && longest.unit === 'w') ||
      (unit === longest.unit && it.streak > longest.streak)
    if (better) longest = { name: it.habit.name, streak: it.streak, unit }
  }
  return { active, total: items.length, longest, warning }
}

/** { probability: 2, brainteaser: 0, leetcode: 1 } → "2 prob · 0 brain · 1 lc". */
export function questionsLine(byKind: Partial<Record<string, number>>): string {
  const n = (k: string) => byKind[k] ?? 0
  return `${n('probability')} prob · ${n('brainteaser')} brain · ${n('leetcode')} lc`
}

export function mvdLine(mvd: Pick<MvdStatus, 'met' | 'requirements'>): {
  text: string
  ok: boolean
} {
  if (mvd.met) return { text: 'MVD met', ok: true }
  const met = mvd.requirements.filter((r) => r.met).length
  return { text: `MVD: ${met} of ${mvd.requirements.length} requirements`, ok: false }
}

/** True from the shutdown time ("HH:MM", local) until the 04:00 day rollover. */
export function isEveningLocal(date: Date, shutdownTime: string): boolean {
  if (date.getHours() < DEFAULT_ROLLOVER_HOUR) return true
  return date.getHours() * 60 + date.getMinutes() >= parseHHMM(shutdownTime)
}

/** "No reviews due" / "1 review due" / "12 reviews due". */
export function dueReviewsLine(count: number): string {
  if (count <= 0) return 'No reviews due'
  return count === 1 ? '1 review due' : `${count} reviews due`
}

/**
 * The phone's one-line summary under the date, e.g. "Focus 1h 20m / 5h 00m · 4 questions · habits 2/5".
 * Parts whose data hasn't loaded are left out; null when nothing has loaded.
 */
export function compactLine(d: {
  focusMinutes?: number
  targetMinutes?: number
  questions?: number
  habitsChecked?: number
  habitsTotal?: number
}): string | null {
  const parts: string[] = []
  if (d.focusMinutes !== undefined) {
    parts.push(
      d.targetMinutes
        ? `Focus ${formatMinutes(d.focusMinutes)} / ${formatMinutes(d.targetMinutes)}`
        : `Focus ${formatMinutes(d.focusMinutes)}`,
    )
  }
  if (d.questions !== undefined)
    parts.push(`${d.questions} question${d.questions === 1 ? '' : 's'}`)
  if (d.habitsChecked !== undefined && d.habitsTotal !== undefined && d.habitsTotal > 0) {
    parts.push(`habits ${d.habitsChecked}/${d.habitsTotal}`)
  }
  return parts.length ? parts.join(' · ') : null
}
