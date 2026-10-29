import { describe, expect, it } from 'vitest'
import { formatMs, formatSolve, formatStat, penaltyLabel } from './format'

describe('formatMs', () => {
  it('formats seconds and minutes, truncating to centiseconds', () => {
    expect(formatMs(12_340)).toBe('12.34')
    expect(formatMs(12_349)).toBe('12.34')
    expect(formatMs(62_340)).toBe('1:02.34')
    expect(formatMs(0)).toBe('0.00')
    expect(formatMs(950)).toBe('0.95')
    expect(formatMs(600_000)).toBe('10:00.00')
  })
})

describe('formatSolve / formatStat', () => {
  it('labels penalties', () => {
    expect(formatSolve(12_340, 'none')).toBe('12.34')
    expect(formatSolve(12_340, '+2')).toBe('14.34+')
    expect(formatSolve(12_340, 'dnf')).toBe('DNF (12.34)')
    expect(penaltyLabel('dnf')).toBe('DNF')
    expect(penaltyLabel('+2')).toBe('+2')
    expect(penaltyLabel('none')).toBe('')
  })
  it('shows a dash for missing stats', () => {
    expect(formatStat(null)).toBe('—')
    expect(formatStat(9_870)).toBe('9.87')
  })
})
