import { describe, expect, it } from 'vitest'
import {
  compactLine,
  dueReviewsLine,
  isEveningLocal,
  mvdLine,
  questionsLine,
  sharePct,
  streakSummary,
  tierMinutes,
} from './today'

const tracks = [
  { key: 'a', tier: 1 as const },
  { key: 'b', tier: 2 as const },
]

describe('tierMinutes', () => {
  it('sums only the tier', () => {
    const by = [
      { track_key: 'a', minutes: 30 },
      { track_key: 'b', minutes: 20 },
      { track_key: 'a', minutes: 10 },
      { track_key: 'zzz', minutes: 99 },
    ]
    expect(tierMinutes(by, tracks, 1)).toBe(40)
    expect(tierMinutes(by, tracks, 3)).toBe(0)
    expect(tierMinutes([], tracks, 1)).toBe(0)
  })
})

describe('sharePct', () => {
  it('rounds and guards zero', () => {
    expect(sharePct(1, 3)).toBe(33)
    expect(sharePct(5, 0)).toBe(0)
  })
})

describe('streakSummary', () => {
  const item = (name: string, streak: number, w = false) => ({
    habit: { name },
    streak,
    never_miss_twice_warning: w,
  })
  it('handles empty', () => {
    expect(streakSummary([])).toEqual({ active: 0, total: 0, longest: null, warning: false })
  })
  it('finds longest and warning', () => {
    const s = streakSummary([item('x', 0), item('y', 4), item('z', 9, true)])
    expect(s).toEqual({
      active: 2,
      total: 3,
      longest: { name: 'z', streak: 9, unit: 'd' },
      warning: true,
    })
  })
  it('never ranks weeks against days', () => {
    const weekly = {
      habit: { name: 'gym', cadence: 'daily', target_per_week: 5 },
      streak: 3,
      never_miss_twice_warning: false,
    }
    const daily = { habit: { name: 'read' }, streak: 2, never_miss_twice_warning: false }
    expect(streakSummary([weekly, daily]).longest).toEqual({ name: 'read', streak: 2, unit: 'd' })
    expect(streakSummary([weekly]).longest).toEqual({ name: 'gym', streak: 3, unit: 'w' })
  })
})

describe('lines', () => {
  it('questionsLine', () => {
    expect(questionsLine({ probability: 2, leetcode: 1 })).toBe('2 prob · 0 brain · 1 lc')
  })
  it('mvdLine', () => {
    const r = (met: boolean) => ({ label: 'l', target: 1, actual: 0, met })
    expect(mvdLine({ met: true, requirements: [r(true)] })).toEqual({ text: 'MVD met', ok: true })
    expect(mvdLine({ met: false, requirements: [r(true), r(false), r(false)] })).toEqual({
      text: 'MVD: 1 of 3 requirements',
      ok: false,
    })
  })
})

describe('isEveningLocal', () => {
  it('compares to shutdown time and covers pre-rollover hours', () => {
    expect(isEveningLocal(new Date(2026, 9, 26, 19, 59), '20:00')).toBe(false)
    expect(isEveningLocal(new Date(2026, 9, 26, 20, 0), '20:00')).toBe(true)
    expect(isEveningLocal(new Date(2026, 9, 27, 1, 0), '20:00')).toBe(true)
    expect(isEveningLocal(new Date(2026, 9, 27, 4, 0), '20:00')).toBe(false)
  })
})

describe('dueReviewsLine', () => {
  it('pluralises', () => {
    expect(dueReviewsLine(0)).toBe('No reviews due')
    expect(dueReviewsLine(1)).toBe('1 review due')
    expect(dueReviewsLine(12)).toBe('12 reviews due')
  })
})

describe('compactLine', () => {
  it('joins the parts that have loaded', () => {
    expect(
      compactLine({
        focusMinutes: 80,
        targetMinutes: 300,
        questions: 4,
        habitsChecked: 2,
        habitsTotal: 5,
      }),
    ).toBe('Focus 1h 20m / 5h 00m · 4 questions · habits 2/5')
  })
  it('handles singular, missing target and no habits', () => {
    expect(compactLine({ focusMinutes: 0, questions: 1, habitsChecked: 0, habitsTotal: 0 })).toBe(
      'Focus 0m · 1 question',
    )
  })
  it('is null before anything loads', () => {
    expect(compactLine({})).toBeNull()
  })
})
