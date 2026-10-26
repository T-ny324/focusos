import { describe, expect, it } from 'vitest'
import {
  RATING_LABELS,
  cleanTop3,
  formatTimeOfDay,
  padTop3,
  ratingDots,
  ratingLabel,
} from './ritual'

describe('cleanTop3', () => {
  it('trims, drops blanks and keeps order', () => {
    expect(cleanTop3(['  Finish review ', '', '   ', 'Apply to 2 roles'])).toEqual([
      'Finish review',
      'Apply to 2 roles',
    ])
  })
  it('caps at three after cleaning', () => {
    expect(cleanTop3(['a', ' ', 'b', 'c', 'd'])).toEqual(['a', 'b', 'c'])
  })
  it('returns [] for empty or all-blank input', () => {
    expect(cleanTop3([])).toEqual([])
    expect(cleanTop3(['', '  ', '\t'])).toEqual([])
  })
  it('does not mutate its input', () => {
    const input = [' x ', '', 'y']
    cleanTop3(input)
    expect(input).toEqual([' x ', '', 'y'])
  })
})

describe('padTop3', () => {
  it('pads short lists with empty strings', () => {
    expect(padTop3([])).toEqual(['', '', ''])
    expect(padTop3(['a'])).toEqual(['a', '', ''])
  })
  it('keeps exactly three entries', () => {
    expect(padTop3(['a', 'b', 'c', 'd'])).toEqual(['a', 'b', 'c'])
  })
})

describe('ratingLabel', () => {
  it('maps 1–5 to the shutdown labels', () => {
    expect([1, 2, 3, 4, 5].map(ratingLabel)).toEqual([...RATING_LABELS])
    expect(ratingLabel(1)).toBe('wasted')
    expect(ratingLabel(5)).toBe('excellent')
  })
  it('is empty for anything else', () => {
    expect(ratingLabel(0)).toBe('')
    expect(ratingLabel(6)).toBe('')
    expect(ratingLabel(2.5)).toBe('')
    expect(ratingLabel(null)).toBe('')
    expect(ratingLabel(undefined)).toBe('')
  })
})

describe('ratingDots', () => {
  it('renders filled and hollow dots out of five', () => {
    expect(ratingDots(3)).toBe('●●●○○')
    expect(ratingDots(1)).toBe('●○○○○')
    expect(ratingDots(5)).toBe('●●●●●')
  })
  it('never shows a fake zero', () => {
    expect(ratingDots(null)).toBe('')
    expect(ratingDots(0)).toBe('')
    expect(ratingDots(undefined)).toBe('')
  })
})

describe('formatTimeOfDay', () => {
  it('formats a timestamp as local HH:MM, zero-padded', () => {
    // Built from local components so the expectation holds in any timezone.
    expect(formatTimeOfDay(new Date(2026, 9, 26, 8, 5).toISOString())).toBe('08:05')
    expect(formatTimeOfDay(new Date(2026, 9, 26, 22, 40).toISOString())).toBe('22:40')
  })
  it('is empty for an unparseable value', () => {
    expect(formatTimeOfDay('not a date')).toBe('')
  })
})
