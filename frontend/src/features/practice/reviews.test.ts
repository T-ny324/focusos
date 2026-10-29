import { describe, expect, it } from 'vitest'
import { formatInterval, queueProgress, resultForKey } from './reviews'

describe('resultForKey', () => {
  it('maps digits and enter', () => {
    expect(resultForKey('1')).toBe('again')
    expect(resultForKey('2')).toBe('hard')
    expect(resultForKey('3')).toBe('good')
    expect(resultForKey('4')).toBe('easy')
    expect(resultForKey('enter')).toBe('good')
    expect(resultForKey('Enter')).toBe('good')
  })
  it('ignores other keys', () => {
    expect(resultForKey('5')).toBeNull()
    expect(resultForKey('x')).toBeNull()
    expect(resultForKey('')).toBeNull()
  })
})

describe('formatInterval', () => {
  it('uses days, weeks, months', () => {
    expect(formatInterval(1)).toBe('1 d')
    expect(formatInterval(6)).toBe('6 d')
    expect(formatInterval(21)).toBe('3 w')
    expect(formatInterval(60)).toBe('2 mo')
    expect(formatInterval(180)).toBe('6 mo')
  })
})

describe('queueProgress', () => {
  it('formats position', () => {
    expect(queueProgress(2, 12)).toBe('3 of 12 due')
    expect(queueProgress(0, 1)).toBe('1 of 1 due')
  })
  it('handles empty and overrun', () => {
    expect(queueProgress(0, 0)).toBe('Nothing due')
    expect(queueProgress(5, 3)).toBe('3 of 3 due')
  })
})
