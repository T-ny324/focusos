import { describe, expect, it } from 'vitest'
import {
  clampPct,
  formatMinutesCompact,
  formatMinutesVsTarget,
  formatTargetInput,
  groupByTier,
  isPresetKind,
  lastNotesLine,
  nextOrder,
  parseTargetInput,
  pctOf,
  sortItems,
  tierColorClass,
  tierDotClass,
  isoWeekBounds,
} from './progress'
import type { Track } from './types'

function track(key: string, tier: 1 | 2 | 3, sort_order: number): Track {
  return {
    key,
    name: key,
    tier,
    weight: 1,
    weekly_target_minutes: 0,
    color: null,
    url: null,
    default_preset: 'deepwork',
    description: null,
    active: true,
    sort_order,
  }
}

describe('pctOf', () => {
  it('is a whole-number percentage of done/total', () => {
    expect(pctOf(1, 4)).toBe(25)
    expect(pctOf(2, 3)).toBe(67)
    expect(pctOf(130, 600)).toBe(22)
  })
  it('is 0 with no total', () => {
    expect(pctOf(0, 0)).toBe(0)
    expect(pctOf(3, 0)).toBe(0)
    expect(pctOf(3, -1)).toBe(0)
  })
  it('does not clamp an overshoot (honest numbers)', () => {
    expect(pctOf(720, 600)).toBe(120)
  })
  it('survives NaN', () => {
    expect(pctOf(Number.NaN, 10)).toBe(0)
  })
})

describe('clampPct', () => {
  it('rounds and clamps to 0–100', () => {
    expect(clampPct(-5)).toBe(0)
    expect(clampPct(42.6)).toBe(43)
    expect(clampPct(140)).toBe(100)
    expect(clampPct(Number.NaN)).toBe(0)
  })
})

describe('formatMinutesCompact', () => {
  it('drops zero parts and padding', () => {
    expect(formatMinutesCompact(0)).toBe('0m')
    expect(formatMinutesCompact(45)).toBe('45m')
    expect(formatMinutesCompact(60)).toBe('1h')
    expect(formatMinutesCompact(130)).toBe('2h 10m')
    expect(formatMinutesCompact(600)).toBe('10h')
    expect(formatMinutesCompact(605)).toBe('10h 5m')
  })
  it('treats negatives and NaN as 0', () => {
    expect(formatMinutesCompact(-3)).toBe('0m')
    expect(formatMinutesCompact(Number.NaN)).toBe('0m')
  })
})

describe('formatMinutesVsTarget', () => {
  it('matches the spec example', () => {
    expect(formatMinutesVsTarget(130, 600)).toBe('2h 10m / 10h (22%)')
  })
  it('handles zero progress and overshoot', () => {
    expect(formatMinutesVsTarget(0, 90)).toBe('0m / 1h 30m (0%)')
    expect(formatMinutesVsTarget(720, 600)).toBe('12h / 10h (120%)')
  })
  it('says so when there is no target', () => {
    expect(formatMinutesVsTarget(25, 0)).toBe('25m / no target')
  })
})

describe('parseTargetInput', () => {
  it('reads h:mm', () => {
    expect(parseTargetInput('10:30')).toBe(630)
    expect(parseTargetInput('0:45')).toBe(45)
    expect(parseTargetInput(' 1:5 ')).toBe(65)
  })
  it('reads hours and minutes words', () => {
    expect(parseTargetInput('10h 30m')).toBe(630)
    expect(parseTargetInput('10h30')).toBe(630)
    expect(parseTargetInput('10h')).toBe(600)
    expect(parseTargetInput('2.5h')).toBe(150)
    expect(parseTargetInput('1H 5M')).toBe(65)
  })
  it('reads plain minutes', () => {
    expect(parseTargetInput('630')).toBe(630)
    expect(parseTargetInput('630m')).toBe(630)
    expect(parseTargetInput('0')).toBe(0)
  })
  it('rejects what it cannot read', () => {
    expect(parseTargetInput('')).toBeNull()
    expect(parseTargetInput('   ')).toBeNull()
    expect(parseTargetInput('10:75')).toBeNull()
    expect(parseTargetInput('ten')).toBeNull()
    expect(parseTargetInput('-5')).toBeNull()
    expect(parseTargetInput('1.5')).toBeNull()
  })
  it('round-trips formatTargetInput', () => {
    for (const m of [0, 5, 60, 630, 1439, 2000]) {
      expect(parseTargetInput(formatTargetInput(m))).toBe(m)
    }
  })
})

describe('formatTargetInput', () => {
  it('formats as h:mm without padding the hours', () => {
    expect(formatTargetInput(630)).toBe('10:30')
    expect(formatTargetInput(600)).toBe('10:00')
    expect(formatTargetInput(5)).toBe('0:05')
    expect(formatTargetInput(0)).toBe('0:00')
    expect(formatTargetInput(-10)).toBe('0:00')
  })
})

describe('tier classes', () => {
  it('maps tiers to tokens and unknowns to muted', () => {
    expect(tierColorClass(1)).toBe('text-tier1')
    expect(tierColorClass(2)).toBe('text-tier2')
    expect(tierColorClass(3)).toBe('text-tier3')
    expect(tierColorClass(7)).toBe('text-muted')
    expect(tierDotClass(1)).toBe('bg-tier1')
    expect(tierDotClass(0)).toBe('bg-muted')
  })
})

describe('isPresetKind', () => {
  it('accepts the three presets only', () => {
    expect(isPresetKind('pomodoro')).toBe(true)
    expect(isPresetKind('deepwork')).toBe(true)
    expect(isPresetKind('free')).toBe(true)
    expect(isPresetKind('')).toBe(false)
    expect(isPresetKind('sprint')).toBe(false)
  })
})

describe('lastNotesLine', () => {
  it('returns the last non-blank line', () => {
    expect(lastNotesLine('[2026-10-26] first\n[2026-10-27] second')).toBe('[2026-10-27] second')
    expect(lastNotesLine('only\n\n  \n')).toBe('only')
  })
  it('is null for empty notes', () => {
    expect(lastNotesLine(null)).toBeNull()
    expect(lastNotesLine(undefined)).toBeNull()
    expect(lastNotesLine('')).toBeNull()
    expect(lastNotesLine(' \n ')).toBeNull()
  })
})

describe('groupByTier', () => {
  it('groups 1→3 and keeps seeded order inside a tier', () => {
    const groups = groupByTier([
      track('cube', 3, 9),
      track('fpga', 2, 5),
      track('leetcode', 1, 3),
      track('tradinginterview', 1, 0),
      track('quantum', 2, 6),
    ])
    expect(groups.map((g) => g.tier)).toEqual([1, 2, 3])
    expect(groups[0].tracks.map((t) => t.key)).toEqual(['tradinginterview', 'leetcode'])
    expect(groups[1].tracks.map((t) => t.key)).toEqual(['fpga', 'quantum'])
    expect(groups[2].tracks.map((t) => t.key)).toEqual(['cube'])
  })
  it('omits empty tiers and handles no tracks', () => {
    expect(groupByTier([])).toEqual([])
    expect(groupByTier([track('chess', 3, 0)]).map((g) => g.tier)).toEqual([3])
  })
  it('does not mutate its input', () => {
    const input = [track('b', 2, 1), track('a', 1, 0)]
    groupByTier(input)
    expect(input.map((t) => t.key)).toEqual(['b', 'a'])
  })
})

describe('sortItems / nextOrder', () => {
  it('sorts by order then id without mutating', () => {
    const input = [
      { id: 3, order: 1 },
      { id: 1, order: 2 },
      { id: 2, order: 1 },
    ]
    expect(sortItems(input).map((i) => i.id)).toEqual([2, 3, 1])
    expect(input.map((i) => i.id)).toEqual([3, 1, 2])
  })
  it('suggests max order + 1, or 0 when empty', () => {
    expect(nextOrder([])).toBe(0)
    expect(nextOrder([{ order: 0 }, { order: 4 }, { order: 2 }])).toBe(5)
  })
})

describe('isoWeekBounds', () => {
  it('returns Monday..Sunday of the ISO week', () => {
    expect(isoWeekBounds('2026-10-26')).toEqual({ start: '2026-10-26', end: '2026-11-01' })
    expect(isoWeekBounds('2026-11-01')).toEqual({ start: '2026-10-26', end: '2026-11-01' })
    expect(isoWeekBounds('2026-10-28')).toEqual({ start: '2026-10-26', end: '2026-11-01' })
  })
})
