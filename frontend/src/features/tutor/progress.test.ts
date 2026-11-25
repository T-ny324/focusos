import { describe, expect, it } from 'vitest'
import {
  barWidth,
  formatPct,
  groupTopicsByTrack,
  parseWeight,
  splitByStatus,
  swapOrder,
  trackSummary,
} from './progress'
import type { TopicOut, TrackProgressOut } from './types'

const tr = (slug: string, sort_order: number, status = 'active') => ({
  slug,
  name: slug,
  sort_order,
  status,
})
const topic = (id: number, track: string, name: string, archived = false, sort = 0): TopicOut => ({
  id,
  track_id: 1,
  track,
  name,
  slug: name,
  sort_order: sort,
  active: !archived,
  archived_at: null,
  archived,
  created_at: '',
})

describe('formatPct / barWidth', () => {
  it('formats and handles null', () => {
    expect(formatPct(62.6)).toBe('63 %')
    expect(formatPct(0)).toBe('0 %')
    expect(formatPct(null)).toBe('no data')
    expect(barWidth(null)).toBe(0)
    expect(barWidth(140)).toBe(100)
    expect(barWidth(-3)).toBe(0)
  })
})

describe('splitByStatus', () => {
  it('splits and sorts', () => {
    const r = splitByStatus([tr('b', 2), tr('x', 0, 'archived'), tr('a', 1)])
    expect(r.active.map((t) => t.slug)).toEqual(['a', 'b'])
    expect(r.archived.map((t) => t.slug)).toEqual(['x'])
  })
})

describe('groupTopicsByTrack', () => {
  it('groups by slug, active first', () => {
    const g = groupTopicsByTrack([topic(1, 'a', 'z', true), topic(2, 'a', 'y'), topic(3, 'b', 'w')])
    expect(g.get('a')?.map((t) => t.id)).toEqual([2, 1])
    expect(g.get('b')).toHaveLength(1)
    expect(g.get('c')).toBeUndefined()
  })
})

describe('swapOrder', () => {
  const ts = [tr('a', 10), tr('b', 20), tr('c', 30)]
  it('swaps with neighbour', () => {
    expect(swapOrder(ts, 1, -1)).toEqual([
      { slug: 'b', sort_order: 10 },
      { slug: 'a', sort_order: 20 },
    ])
    expect(swapOrder(ts, 1, 1)).toEqual([
      { slug: 'b', sort_order: 30 },
      { slug: 'c', sort_order: 20 },
    ])
  })
  it('does nothing at the ends', () => {
    expect(swapOrder(ts, 0, -1)).toEqual([])
    expect(swapOrder(ts, 2, 1)).toEqual([])
  })
  it('nudges on equal sort orders', () => {
    expect(swapOrder([tr('a', 0), tr('b', 0)], 1, -1)).toEqual([{ slug: 'b', sort_order: -1 }])
  })
})

describe('parseWeight', () => {
  it('validates', () => {
    expect(parseWeight('2.5')).toEqual({ ok: true, value: 2.5 })
    expect(parseWeight('0').ok).toBe(false)
    expect(parseWeight('').ok).toBe(false)
    expect(parseWeight('abc').ok).toBe(false)
  })
})

describe('trackSummary', () => {
  it('renders', () => {
    const t = {
      topics_seen: 3,
      topics: 5,
      mean_level: 1.44,
      weight: 2,
      target_level: 3,
    } as TrackProgressOut
    expect(trackSummary(t)).toBe('3/5 topics seen · mean level 1.4 · weight 2 · target L3')
    expect(trackSummary({ ...t, mean_level: null })).toContain('mean level –')
  })
})
