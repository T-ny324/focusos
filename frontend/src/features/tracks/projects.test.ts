import { describe, expect, it } from 'vitest'
import {
  defaultProjectTrack,
  nextActions,
  parseMinutesInput,
  relativeDay,
  sortProjects,
} from './projects'
import type { ProjectOut, Track } from './types'

const p = (id: number, status: ProjectOut['status'], updated_at: string, next = 'x') =>
  ({ id, status, updated_at, next_action: next }) as ProjectOut

describe('sortProjects', () => {
  it('orders by status then updated_at desc', () => {
    const out = sortProjects([
      p(1, 'done', '2026-10-28T10:00:00Z'),
      p(2, 'paused', '2026-10-28T10:00:00Z'),
      p(3, 'active', '2026-10-01T10:00:00Z'),
      p(4, 'active', '2026-10-20T10:00:00Z'),
    ])
    expect(out.map((x) => x.id)).toEqual([4, 3, 2, 1])
  })
  it('does not mutate', () => {
    const input = [p(1, 'done', '2026-01-01T00:00:00Z'), p(2, 'active', '2026-01-01T00:00:00Z')]
    sortProjects(input)
    expect(input[0].id).toBe(1)
  })
})

describe('relativeDay', () => {
  const today = '2026-10-29'
  it('formats days', () => {
    expect(relativeDay('2026-10-29T12:00:00', today)).toBe('today')
    expect(relativeDay('2026-10-28T12:00:00', today)).toBe('yesterday')
    expect(relativeDay('2026-10-26T12:00:00', today)).toBe('3 d ago')
  })
  it('handles missing and invalid', () => {
    expect(relativeDay(null, today)).toBe('—')
    expect(relativeDay('nope', today)).toBe('—')
  })
})

describe('parseMinutesInput', () => {
  it('parses', () => {
    expect(parseMinutesInput('')).toBe(0)
    expect(parseMinutesInput('45')).toBe(45)
    expect(parseMinutesInput('1h30')).toBe(90)
    expect(parseMinutesInput('1:30')).toBe(90)
    expect(parseMinutesInput('abc')).toBeNull()
  })
})

describe('nextActions', () => {
  it('keeps active with next action, max N', () => {
    const list = [
      p(1, 'active', '2026-10-01T00:00:00Z'),
      p(2, 'paused', '2026-10-02T00:00:00Z'),
      p(3, 'active', '2026-10-03T00:00:00Z', '  '),
      p(4, 'active', '2026-10-04T00:00:00Z'),
    ]
    expect(nextActions(list, 5).map((x) => x.id)).toEqual([4, 1])
    expect(nextActions(list, 1)).toHaveLength(1)
  })
})

describe('defaultProjectTrack', () => {
  const t = (key: string, tier: 1 | 2 | 3, sort_order: number, active = true) =>
    ({ key, tier, sort_order, active }) as Track
  it('prefers the first active tier 2 track', () => {
    expect(
      defaultProjectTrack([t('a', 1, 0), t('c', 2, 2), t('b', 2, 1), t('x', 2, 0, false)]),
    ).toBe('b')
    expect(defaultProjectTrack([t('a', 3, 0), t('b', 1, 1)])).toBe('b')
    expect(defaultProjectTrack([])).toBe('')
  })
})
