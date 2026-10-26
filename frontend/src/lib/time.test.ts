import { describe, expect, it } from 'vitest'
import { dayKeyFor, formatClock, formatMinutes, parseHHMM, toHHMM } from './time'

describe('dayKeyFor', () => {
  it('rolls over at 04:00', () => {
    expect(dayKeyFor(new Date(2026, 9, 26, 3, 59))).toBe('2026-10-25')
    expect(dayKeyFor(new Date(2026, 9, 26, 4, 0))).toBe('2026-10-26')
  })
  it('respects a custom rollover hour', () => {
    expect(dayKeyFor(new Date(2026, 0, 1, 1, 0), 0)).toBe('2026-01-01')
    expect(dayKeyFor(new Date(2026, 0, 1, 1, 0), 2)).toBe('2025-12-31')
  })
})

describe('formatters', () => {
  it('formatMinutes', () => {
    expect(formatMinutes(0)).toBe('0m')
    expect(formatMinutes(45)).toBe('45m')
    expect(formatMinutes(125)).toBe('2h 05m')
  })
  it('formatClock', () => {
    expect(formatClock(1500)).toBe('25:00')
    expect(formatClock(3661)).toBe('1:01:01')
    expect(formatClock(-5)).toBe('00:00')
  })
  it('HH:MM round trip', () => {
    expect(parseHHMM('09:30')).toBe(570)
    expect(toHHMM(570)).toBe('09:30')
    expect(toHHMM(1500)).toBe('01:00')
  })
})
