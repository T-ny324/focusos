import { describe, expect, it } from 'vitest'
import {
  applyCheck,
  cadenceLabel,
  createdDayKey,
  defaultTarget,
  formatStreak,
  isTrueDaily,
  replaceTodayItem,
  streakUnit,
} from './model'
import type { HabitOut, HabitsToday, HabitTodayItem } from './types'

function habit(id: number, cadence: HabitOut['cadence'] = 'daily', target = 7): HabitOut {
  return {
    id,
    name: `Habit ${id}`,
    description: null,
    cadence,
    target_per_week: target,
    active: true,
    sort_order: id,
    created_at: '2026-10-01T09:00:00Z',
  }
}

function item(id: number, checked: boolean, extra: Partial<HabitTodayItem> = {}): HabitTodayItem {
  return {
    habit: habit(id),
    checked,
    streak: 0,
    missed_yesterday: false,
    never_miss_twice_warning: false,
    ...extra,
  }
}

const today: HabitsToday = {
  day_key: '2026-10-26',
  items: [
    item(1, false, { missed_yesterday: true, never_miss_twice_warning: true }),
    item(2, true),
  ],
  checked: 1,
  total: 2,
}

describe('cadence helpers', () => {
  it('only daily/7 habits count streaks in days', () => {
    expect(isTrueDaily(habit(1))).toBe(true)
    expect(isTrueDaily(habit(1, 'daily', 5))).toBe(false)
    expect(isTrueDaily(habit(1, 'weekly', 7))).toBe(false)
    expect(streakUnit(habit(1))).toBe('day')
    expect(streakUnit(habit(1, 'weekly', 1))).toBe('week')
  })
  it('formats streaks honestly, zero included', () => {
    expect(formatStreak(0, 'day')).toBe('0d')
    expect(formatStreak(3, 'week')).toBe('3w')
    expect(formatStreak(1, 'day', 'long')).toBe('1 day')
    expect(formatStreak(12, 'week', 'long')).toBe('12 weeks')
  })
  it('labels cadence and target', () => {
    expect(cadenceLabel(habit(1))).toBe('every day')
    expect(cadenceLabel(habit(1, 'daily', 5))).toBe('5 days a week')
    expect(cadenceLabel(habit(1, 'weekly', 1))).toBe('once a week')
    expect(cadenceLabel(habit(1, 'weekly', 3))).toBe('3× a week')
    expect(defaultTarget('daily')).toBe(7)
    expect(defaultTarget('weekly')).toBe(1)
  })
})

describe('createdDayKey', () => {
  it('parses the API timestamp, microseconds included, into a day key', () => {
    // Local clock on this machine; only the parse + rollover path is under test.
    const key = createdDayKey('2026-10-26T12:00:00.078591Z')
    expect(key).toMatch(/^\d{4}-\d{2}-\d{2}$/)
    expect(key).toBe(createdDayKey('2026-10-26T12:00:00.078Z'))
  })
})

describe('applyCheck', () => {
  it('flips the row, clears the pending warning and recounts', () => {
    const next = applyCheck(today, 1, true)
    expect(next.items[0].checked).toBe(true)
    expect(next.items[0].never_miss_twice_warning).toBe(false)
    expect(next.items[0].missed_yesterday).toBe(true) // stays true for the day, as the server does
    expect(next.checked).toBe(2)
    expect(next.total).toBe(2)
    expect(today.items[0].checked).toBe(false) // input untouched
  })
  it('unchecking keeps the warning as it was (the server recomputes it)', () => {
    const next = applyCheck(today, 2, false)
    expect(next.items[1].checked).toBe(false)
    expect(next.checked).toBe(0)
  })
  it('ignores unknown ids', () => {
    expect(applyCheck(today, 99, true)).toEqual(today)
  })
})

describe('replaceTodayItem', () => {
  it('swaps in the server row and recounts', () => {
    const fresh = item(1, true, { streak: 4, missed_yesterday: true })
    const next = replaceTodayItem(today, fresh)
    expect(next.items[0]).toBe(fresh)
    expect(next.items[1]).toBe(today.items[1])
    expect(next.checked).toBe(2)
  })
})
