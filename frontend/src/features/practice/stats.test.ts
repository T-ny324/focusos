import { describe, expect, it } from 'vitest'
import {
  accuracyClass,
  formatMins,
  formatPct,
  isoWeekKey,
  kindsWithData,
  lastWeekKeys,
  parseMinutes,
  pivotTrend,
  shiftDayKey,
  stopwatchMinutes,
  weekKeyFor,
  weekLabel,
} from './stats'
import type { AccuracyTrendPoint } from './types'

describe('day keys', () => {
  it('shiftDayKey crosses month and year boundaries', () => {
    expect(shiftDayKey('2026-10-26', -1)).toBe('2026-10-25')
    expect(shiftDayKey('2026-03-01', -1)).toBe('2026-02-28')
    expect(shiftDayKey('2026-01-01', -1)).toBe('2025-12-31')
    expect(shiftDayKey('2026-10-26', 7)).toBe('2026-11-02')
  })
})

describe('ISO week keys (mirror backend clock.week_key_for)', () => {
  it('matches Python isocalendar', () => {
    expect(isoWeekKey(new Date(2026, 9, 26))).toBe('2026-W44') // Monday 26 Oct 2026
    expect(isoWeekKey(new Date(2026, 9, 25))).toBe('2026-W43') // Sunday
    expect(isoWeekKey(new Date(2026, 0, 1))).toBe('2026-W01') // Thursday
    expect(isoWeekKey(new Date(2027, 0, 1))).toBe('2026-W53') // Friday → last week of 2026
    expect(isoWeekKey(new Date(2024, 11, 30))).toBe('2025-W01') // Monday → first week of 2025
  })
  it('weekKeyFor parses a day key', () => {
    expect(weekKeyFor('2026-10-26')).toBe('2026-W44')
  })
  it('lastWeekKeys ends with the current week, oldest first', () => {
    expect(lastWeekKeys(3, '2026-10-26')).toEqual(['2026-W42', '2026-W43', '2026-W44'])
    expect(lastWeekKeys(2, '2026-01-05')).toEqual(['2026-W01', '2026-W02'])
  })
  it('weekLabel strips the year', () => {
    expect(weekLabel('2026-W04')).toBe('W04')
  })
})

describe('pivotTrend', () => {
  const points: AccuracyTrendPoint[] = [
    { week_key: '2026-W43', kind: 'probability', attempts: 3, accuracy: 2 / 3, avg_minutes: 5 },
    { week_key: '2026-W44', kind: 'probability', attempts: 1, accuracy: 1, avg_minutes: 4.5 },
    { week_key: '2026-W44', kind: 'leetcode', attempts: 2, accuracy: 0, avg_minutes: null },
    { week_key: '2020-W01', kind: 'brainteaser', attempts: 9, accuracy: 1, avg_minutes: null },
  ]
  const rows = pivotTrend(points, ['2026-W42', '2026-W43', '2026-W44'])

  it('yields one row per requested week with nulls for gaps', () => {
    expect(rows.map((r) => r.week_key)).toEqual(['2026-W42', '2026-W43', '2026-W44'])
    expect(rows[0]).toMatchObject({ probability: null, brainteaser: null, leetcode: null })
    expect(rows[1].probability).toBe(66.7)
    expect(rows[2]).toMatchObject({ probability: 100, leetcode: 0, brainteaser: null })
  })
  it('carries attempts per kind', () => {
    expect(rows[2].attempts).toEqual({ probability: 1, brainteaser: 0, leetcode: 2 })
  })
  it('ignores points outside the window', () => {
    expect(rows.every((r) => r.brainteaser === null)).toBe(true)
  })
  it('kindsWithData keeps enum order', () => {
    expect(kindsWithData(rows)).toEqual(['probability', 'leetcode'])
  })
})

describe('parseMinutes', () => {
  it('accepts decimals and mm:ss', () => {
    expect(parseMinutes('4.5')).toBe(4.5)
    expect(parseMinutes('12')).toBe(12)
    expect(parseMinutes(' 3:12 ')).toBe(3.2)
    expect(parseMinutes('0:30')).toBe(0.5)
  })
  it('returns null for blank or invalid input', () => {
    expect(parseMinutes('')).toBeNull()
    expect(parseMinutes('abc')).toBeNull()
    expect(parseMinutes('-3')).toBeNull()
    expect(parseMinutes('3:75')).toBeNull()
  })
})

describe('stopwatchMinutes', () => {
  it('rounds to a tenth with a 0.1 floor', () => {
    expect(stopwatchMinutes(0)).toBeNull()
    expect(stopwatchMinutes(2)).toBe(0.1)
    expect(stopwatchMinutes(192)).toBe(3.2)
    expect(stopwatchMinutes(600)).toBe(10)
  })
})

describe('formatters', () => {
  it('formatPct', () => {
    expect(formatPct(2 / 3)).toBe('67%')
    expect(formatPct(0)).toBe('0%')
  })
  it('formatMins', () => {
    expect(formatMins(null)).toBe('—')
    expect(formatMins(4.5)).toBe('4.5m')
    expect(formatMins(12)).toBe('12m')
    expect(formatMins(3.333)).toBe('3.3m')
  })
  it('accuracyClass thresholds', () => {
    expect(accuracyClass(0.49)).toBe('text-bad')
    expect(accuracyClass(0.5)).toBe('text-warn')
    expect(accuracyClass(0.8)).toBe('text-ok')
  })
})
