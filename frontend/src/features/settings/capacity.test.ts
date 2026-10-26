import { describe, expect, it } from 'vitest'
import { hoursToMinutes, minutesToHours, weeklyTotal } from './capacity'

describe('hoursToMinutes', () => {
  it('converts decimal hours to whole minutes', () => {
    expect(hoursToMinutes(7.5)).toBe(450)
    expect(hoursToMinutes(0.25)).toBe(15)
    expect(hoursToMinutes(8)).toBe(480)
  })
  it('rounds and clamps bad input to 0', () => {
    expect(hoursToMinutes(1 / 3)).toBe(20)
    expect(hoursToMinutes(0)).toBe(0)
    expect(hoursToMinutes(-2)).toBe(0)
    expect(hoursToMinutes(Number.NaN)).toBe(0)
    expect(hoursToMinutes(Number.POSITIVE_INFINITY)).toBe(0)
  })
})

describe('minutesToHours', () => {
  it('converts minutes to hours with two decimals', () => {
    expect(minutesToHours(450)).toBe(7.5)
    expect(minutesToHours(480)).toBe(8)
    expect(minutesToHours(20)).toBe(0.33)
  })
  it('clamps bad input to 0', () => {
    expect(minutesToHours(0)).toBe(0)
    expect(minutesToHours(-5)).toBe(0)
    expect(minutesToHours(Number.NaN)).toBe(0)
  })
  it('round-trips quarter-hour values', () => {
    for (const h of [0, 0.25, 0.5, 0.75, 1, 4.25, 8, 23.75]) {
      expect(minutesToHours(hoursToMinutes(h))).toBe(h)
    }
  })
})

describe('weeklyTotal', () => {
  it('sums the seeded budget', () => {
    expect(
      weeklyTotal({ mon: 480, tue: 480, wed: 480, thu: 480, fri: 480, sat: 240, sun: 240 }),
    ).toBe(2880)
  })
  it('treats missing or invalid days as 0', () => {
    expect(weeklyTotal({})).toBe(0)
    expect(weeklyTotal({ mon: 60, sun: 30 })).toBe(90)
    expect(weeklyTotal({ mon: 60, tue: Number.NaN, wed: -10 })).toBe(60)
  })
})
