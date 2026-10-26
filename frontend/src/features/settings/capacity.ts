/** Pure helpers for the Capacity card: budgets are stored in minutes, edited in hours. */
import type { WeekdayKey } from './types'

export const WEEKDAYS: readonly WeekdayKey[] = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']

export const WEEKDAY_LABELS: Record<WeekdayKey, string> = {
  mon: 'Mon',
  tue: 'Tue',
  wed: 'Wed',
  thu: 'Thu',
  fri: 'Fri',
  sat: 'Sat',
  sun: 'Sun',
}

/** 7.5 → 450. Whole minutes; non-finite or negative input → 0. */
export function hoursToMinutes(hours: number): number {
  if (!Number.isFinite(hours) || hours <= 0) return 0
  return Math.round(hours * 60)
}

/** 450 → 7.5. At most two decimals, so quarter-hour steps round-trip exactly. */
export function minutesToHours(minutes: number): number {
  if (!Number.isFinite(minutes) || minutes <= 0) return 0
  return Math.round((minutes / 60) * 100) / 100
}

/** Sum of the weekly budget in minutes. Missing or invalid days count as 0. */
export function weeklyTotal(budget: Partial<Record<WeekdayKey, number>>): number {
  return WEEKDAYS.reduce((sum, day) => {
    const value = budget[day]
    return sum + (typeof value === 'number' && Number.isFinite(value) && value > 0 ? value : 0)
  }, 0)
}
