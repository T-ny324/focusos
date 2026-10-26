import { describe, expect, it } from 'vitest'
import { mvdSummary, withQuestionCount } from './mvd'

describe('withQuestionCount', () => {
  const seed = { probability: 3, leetcode: 1 }

  it('adds a new kind at the end', () => {
    const next = withQuestionCount(seed, 'brainteaser', 2)
    expect(next).toEqual({ probability: 3, leetcode: 1, brainteaser: 2 })
    expect(Object.keys(next)).toEqual(['probability', 'leetcode', 'brainteaser'])
  })
  it('updates an existing kind in place, keeping order', () => {
    const next = withQuestionCount(seed, 'probability', 5)
    expect(next).toEqual({ probability: 5, leetcode: 1 })
    expect(Object.keys(next)).toEqual(['probability', 'leetcode'])
  })
  it('removes the key when the count is 0, negative or not a number', () => {
    expect(withQuestionCount(seed, 'leetcode', 0)).toEqual({ probability: 3 })
    expect(withQuestionCount(seed, 'leetcode', -1)).toEqual({ probability: 3 })
    expect(withQuestionCount(seed, 'leetcode', Number.NaN)).toEqual({ probability: 3 })
  })
  it('is a no-op when removing a kind that is not set', () => {
    expect(withQuestionCount(seed, 'brainteaser', 0)).toEqual(seed)
  })
  it('rounds fractional counts', () => {
    expect(withQuestionCount(seed, 'probability', 2.7)).toEqual({ probability: 3, leetcode: 1 })
  })
  it('does not mutate its input', () => {
    withQuestionCount(seed, 'probability', 9)
    withQuestionCount(seed, 'leetcode', 0)
    expect(seed).toEqual({ probability: 3, leetcode: 1 })
  })
})

describe('mvdSummary', () => {
  it('lists question counts, focus minutes and habits', () => {
    expect(
      mvdSummary({
        questions: { probability: 3, leetcode: 1 },
        habits_all: true,
        focus_minutes: 0,
      }),
    ).toBe('3 probability + 1 leetcode + all habits')
    expect(
      mvdSummary({ questions: { probability: 3 }, habits_all: false, focus_minutes: 30 }),
    ).toBe('3 probability + 30 min focus')
  })
  it('skips zero counts and says so when nothing is required', () => {
    expect(mvdSummary({ questions: { leetcode: 0 }, habits_all: false, focus_minutes: 0 })).toBe(
      'nothing required',
    )
  })
})
