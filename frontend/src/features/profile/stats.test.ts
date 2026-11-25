import { describe, expect, it } from 'vitest'
import {
  confidenceLabel,
  deltaOf,
  formatDelta,
  formatScore,
  mergeRows,
  normalizeSource,
  pickDefaultCompare,
  rankFallback,
  slugKey,
  toHistoryPoints,
  toRadarData,
  compareTitle,
} from './stats'
import type { SkillRadarAxis, SnapshotValueOut } from './types'

const snap = (id: number, day_key: string) => ({ id, day_key, taken_at: `${day_key}T10:00:00Z` })

function axis(key: string, score: number | null): SkillRadarAxis {
  return {
    attribute_key: key,
    name: key.toUpperCase(),
    score,
    confidence: 0.5,
    basis: 'b',
    sources: [],
  }
}

describe('pickDefaultCompare', () => {
  it('returns null with no snapshots', () => {
    expect(pickDefaultCompare([], '2026-11-15')).toBeNull()
  })
  it('picks the oldest when none is 21+ days old', () => {
    expect(pickDefaultCompare([snap(3, '2026-11-14'), snap(2, '2026-11-01')], '2026-11-15')).toBe(2)
  })
  it('picks the one closest to today-28 when one is 21+ days old', () => {
    // today-28 = 2026-10-18
    const list = [snap(1, '2026-09-01'), snap(2, '2026-10-20'), snap(3, '2026-11-10')]
    expect(pickDefaultCompare(list, '2026-11-15')).toBe(2)
  })
  it('works across a month/DST boundary', () => {
    expect(pickDefaultCompare([snap(1, '2026-03-25'), snap(2, '2026-04-20')], '2026-04-22')).toBe(1)
  })
  it('prefers the older snapshot on a tie', () => {
    // today-28 = 2026-10-18; 10-16 and 10-20 are equidistant
    expect(pickDefaultCompare([snap(2, '2026-10-20'), snap(1, '2026-10-16')], '2026-11-15')).toBe(1)
  })
})

describe('deltaOf', () => {
  it('is null when either side has no data', () => {
    expect(deltaOf(null, 5)).toBeNull()
    expect(deltaOf(5, null)).toBeNull()
  })
  it('signs and rounds', () => {
    expect(deltaOf(60.04, 50)).toEqual({ value: 10, sign: '+' })
    expect(deltaOf(40, 50.5)).toEqual({ value: -10.5, sign: '−' })
    expect(deltaOf(50, 50)).toEqual({ value: 0, sign: '' })
  })
  it('formats', () => {
    expect(formatDelta(deltaOf(40, 50.5))).toBe('−10.5')
    expect(formatDelta(deltaOf(60, 50))).toBe('+10.0')
    expect(formatDelta(null)).toBe('—')
  })
})

describe('confidenceLabel', () => {
  it('buckets at 0.34 and 0.67', () => {
    expect(confidenceLabel(0)).toBe('low')
    expect(confidenceLabel(0.339)).toBe('low')
    expect(confidenceLabel(0.34)).toBe('med')
    expect(confidenceLabel(0.669)).toBe('med')
    expect(confidenceLabel(0.67)).toBe('high')
    expect(confidenceLabel(1)).toBe('high')
  })
})

describe('formatScore', () => {
  it('uses 1 dp and "no data"', () => {
    expect(formatScore(42)).toBe('42.0')
    expect(formatScore(42.26)).toBe('42.3')
    expect(formatScore(null)).toBe('no data')
  })
})

describe('mergeRows', () => {
  const values: SnapshotValueOut[] = [
    { attribute_key: 'a', attribute_name: 'A', score: 30, confidence: 1, basis: '' },
    { attribute_key: 'gone', attribute_name: 'Gone', score: 80, confidence: 1, basis: '' },
    { attribute_key: 'c', attribute_name: 'C', score: null, confidence: 0, basis: '' },
  ]
  it('keys by current axes, drops removed attributes, nulls missing ones', () => {
    const rows = mergeRows([axis('a', 50), axis('b', 60), axis('c', 10)], values)
    expect(rows.map((r) => r.attribute_key)).toEqual(['a', 'b', 'c'])
    expect(rows.map((r) => r.compared)).toEqual([30, null, null])
    expect(rows.map((r) => r.now)).toEqual([50, 60, 10])
  })
  it('has no compared values without a snapshot', () => {
    expect(mergeRows([axis('a', 1)], null)[0].compared).toBeNull()
  })
})

describe('rankFallback', () => {
  it('picks disjoint top/bottom 2 among scored axes', () => {
    const r = rankFallback([
      axis('a', 10),
      axis('b', 90),
      axis('c', null),
      axis('d', 50),
      axis('e', 70),
      axis('f', 20),
    ])
    expect(r.strengths).toEqual(['b', 'e'])
    expect(r.weaknesses).toEqual(['a', 'f'])
  })
  it('strengths win the middle with few axes', () => {
    const r = rankFallback([axis('a', 10), axis('b', 20), axis('c', 30)])
    expect(r.strengths).toEqual(['c', 'b'])
    expect(r.weaknesses).toEqual(['a'])
  })
  it('is empty with no data', () => {
    expect(rankFallback([axis('a', null)])).toEqual({ strengths: [], weaknesses: [] })
  })
})

describe('slugKey', () => {
  it('slugifies', () => {
    expect(slugKey('  Mental Maths! ')).toBe('mental_maths')
    expect(slugKey('C++ / Rust')).toBe('c_rust')
    expect(slugKey('')).toBe('')
  })
  it('caps at 40 with no trailing underscore', () => {
    const k = slugKey('a'.repeat(39) + ' b')
    expect(k.length).toBeLessThanOrEqual(40)
    expect(k.endsWith('_')).toBe(false)
  })
})

describe('normalizeSource', () => {
  const full = {
    kind: 'tutor_track' as const,
    ref: 'Prob',
    topic_prefix: ' Bayes ',
    exclude_prefix: '  ',
    window_days: 30,
    weight: 2,
    fallback: false,
    value: 50,
  }
  it('keeps only the fields the kind uses', () => {
    expect(normalizeSource(full)).toEqual({
      kind: 'tutor_track',
      ref: 'Prob',
      topic_prefix: 'Bayes',
      exclude_prefix: null,
      window_days: null,
      weight: 2,
      fallback: false,
      value: null,
    })
    expect(normalizeSource({ ...full, kind: 'track_practice', ref: 'probability' })).toMatchObject({
      window_days: 30,
      topic_prefix: null,
      value: null,
    })
    expect(normalizeSource({ ...full, kind: 'self_rating' })).toMatchObject({
      ref: null,
      value: 50,
      window_days: null,
    })
  })
})

describe('toRadarData', () => {
  it('plots no-data axes at 0 and flags them', () => {
    const rows = mergeRows([axis('a', 50), axis('b', null)], null)
    const d = toRadarData(rows, false)
    expect(d[1]).toMatchObject({ now: 0, nowMissing: true, label: 'B (no data)' })
    expect(d[0]).toMatchObject({ now: 50, nowMissing: false, label: 'A' })
    expect(d[0].comparedMissing).toBe(false)
  })
  it('flags missing compared values only when comparing', () => {
    const rows = mergeRows([axis('a', 50)], [])
    expect(toRadarData(rows, true)[0].comparedMissing).toBe(true)
  })
})

describe('toHistoryPoints', () => {
  it('appends a now point after the snapshots', () => {
    const pts = toHistoryPoints(
      {
        attribute_key: 'a',
        name: 'A',
        points: [
          {
            snapshot_id: 1,
            attribute_name: 'Old A',
            taken_at: 't',
            day_key: '2026-10-01',
            label: null,
            trigger: 'weekly',
            score: 40,
            confidence: 1,
          },
        ],
        current: axis('a', 55),
      },
      '2026-11-15',
    )
    expect(pts[0].name).toBe('Old A')
    expect(pts.map((p) => [p.idx, p.title, p.score])).toEqual([
      [0, 'weekly', 40],
      [1, 'now', 55],
    ])
  })
})

describe('compareTitle', () => {
  it('uses label + day, else trigger + day', () => {
    expect(compareTitle({ label: 'Sprint', trigger: 'manual', day_key: '2026-10-01' })).toBe(
      'Sprint · 2026-10-01',
    )
    expect(compareTitle({ label: null, trigger: 'tutor_session', day_key: '2026-10-01' })).toBe(
      'tutor session · 2026-10-01',
    )
  })
})
