import { describe, expect, it } from 'vitest'
import { formatMs, formatSolve, formatStat, meanSummary, penaltyLabel } from './format'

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

describe('meanSummary', () => {
  it('shows mean, count and DNFs', () => {
    expect(meanSummary(14210, 37, 2)).toBe('mean 14.21 · 37 solves, 2 DNF')
    expect(meanSummary(14210, 1, 0)).toBe('mean 14.21 · 1 solve')
    expect(meanSummary(null, 0, undefined)).toBe('mean — · 0 solves')
    expect(meanSummary(14210, undefined, undefined)).toBe('mean 14.21')
  })
})
