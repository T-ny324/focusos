/** Pure helpers over the habits API shapes (no React, no fetch) — unit-tested in model.test.ts. */
import { dayKeyFor } from '@/lib/time'
import type { HabitOut, HabitsToday, HabitTodayItem } from './types'

export type StreakUnit = 'day' | 'week'
type CadenceLike = Pick<HabitOut, 'cadence' | 'target_per_week'>

/** The backend counts day streaks only for `daily` habits with a 7/week target. */
export function isTrueDaily(habit: CadenceLike): boolean {
  return habit.cadence === 'daily' && habit.target_per_week >= 7
}

export function streakUnit(habit: CadenceLike): StreakUnit {
  return isTrueDaily(habit) ? 'day' : 'week'
}

/** 3 days → "3d" / "3 days"; 1 week → "1w" / "1 week". Zero is shown as zero — no hiding. */
export function formatStreak(
  n: number,
  unit: StreakUnit,
  style: 'short' | 'long' = 'short',
): string {
  if (style === 'short') return `${n}${unit === 'day' ? 'd' : 'w'}`
  return `${n} ${unit}${n === 1 ? '' : 's'}`
}

/** "every day" · "5 days a week" · "once a week" · "3× a week". */
export function cadenceLabel(habit: CadenceLike): string {
  if (habit.cadence === 'daily') {
    return habit.target_per_week >= 7 ? 'every day' : `${habit.target_per_week} days a week`
  }
  return habit.target_per_week <= 1 ? 'once a week' : `${habit.target_per_week}× a week`
}

/** Default weekly target when the cadence changes in a form: daily → 7, weekly → 1. */
export function defaultTarget(cadence: HabitOut['cadence']): number {
  return cadence === 'daily' ? 7 : 1
}

function withCounts(today: HabitsToday, items: HabitTodayItem[]): HabitsToday {
  return { ...today, items, checked: items.filter((it) => it.checked).length, total: items.length }
}

/** Optimistic toggle: flips `checked` for one habit and recounts. Checking clears the pending
 * never-miss-twice warning; the server response (via replaceTodayItem) settles the rest. */
export function applyCheck(today: HabitsToday, habitId: number, checked: boolean): HabitsToday {
  return withCounts(
    today,
    today.items.map((it) =>
      it.habit.id === habitId
        ? {
            ...it,
            checked,
            never_miss_twice_warning: checked ? false : it.never_miss_twice_warning,
          }
        : it,
    ),
  )
}

/** Replace one row with the server's version of it (from POST/DELETE /{id}/check) and recount. */
export function replaceTodayItem(today: HabitsToday, item: HabitTodayItem): HabitsToday {
  return withCounts(
    today,
    today.items.map((it) => (it.habit.id === item.habit.id ? item : it)),
  )
}

/** The logical day a habit was created on (04:00 rollover, local clock — matches the server on
 * Tony's machine). Heatmap cells before this day are shown dimmed and don't count. */
export function createdDayKey(createdAt: string): string {
  // The API sends microseconds ("…06.078591Z"); Date only promises to parse milliseconds.
  return dayKeyFor(new Date(createdAt.replace(/(\.\d{3})\d+/, '$1')))
}
