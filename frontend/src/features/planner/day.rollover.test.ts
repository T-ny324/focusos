import { describe, expect, it } from 'vitest'
import {
  canMove,
  canUndo,
  carryOverTarget,
  carryableBlocks,
  carryOverVisible,
  lateSuggestion,
  logicalMinutes,
  nowMarkerIndex,
} from './day'

const blocks = [
  {
    id: 1,
    start_time: '07:00:00',
    end_time: '07:40:00',
    status: 'partial',
    optional: false,
    action: 'a',
  },
  {
    id: 2,
    start_time: '19:30:00',
    end_time: '20:30:00',
    status: 'planned',
    optional: true,
    action: 'b',
  },
] as const

describe('rollover-aware clock (times before 04:00 end the logical day)', () => {
  it('logicalMinutes', () => {
    expect(logicalMinutes('00:28')).toBe(24 * 60 + 28)
    expect(logicalMinutes('03:59:00')).toBe(24 * 60 + 239)
    expect(logicalMinutes('04:00')).toBe(240)
    expect(logicalMinutes('23:59')).toBe(23 * 60 + 59)
  })

  it('places the now marker after every block at 00:28', () => {
    expect(nowMarkerIndex([...blocks], '00:28')).toBe(1)
    expect(nowMarkerIndex([...blocks], '05:00')).toBe(-1)
    expect(nowMarkerIndex([...blocks], '19:30')).toBe(1)
  })

  it('shows the carry-over banner after midnight when the day is over', () => {
    const view = {
      is_today: true,
      exists: true,
      hard_stop: '20:30:00',
      window: { start: '09:00:00', end: '23:00:00', from_plan: true },
      blocks: [
        {
          kind: 'focus',
          status: 'planned',
          planned_minutes: 60,
          actual_minutes: null,
          moved_to_block_id: null,
        },
      ],
    } as const
    expect(carryOverVisible({ ...view, blocks: [...view.blocks] }, '00:28')).toBe(true)
    expect(carryOverVisible({ ...view, blocks: [...view.blocks] }, '20:00')).toBe(false)
  })

  it('late suggestion uses logical minutes too', () => {
    const view = {
      is_today: true,
      current_block_id: null,
      blocks: [{ ...blocks[0], status: 'planned' as const }, { ...blocks[1] }],
    }
    // 00:28 is 4 h past the 19:30 optional block's own end → it is the reference, no later optional
    expect(lateSuggestion({ ...view, blocks: [...view.blocks] }, '00:28')).toBeNull()
    // at 08:30 the 07:00 block is the reference and the optional 19:30 block is later
    expect(lateSuggestion({ ...view, blocks: [...view.blocks] }, '08:30')).toEqual(['b'])
  })
})

describe('carry-over target and move/undo predicates (reviewer fixes)', () => {
  const base = {
    exists: true,
    hard_stop: '20:30:00',
    window: { start: '09:00:00', end: '23:00:00', from_plan: true },
    blocks: [
      {
        kind: 'focus' as const,
        status: 'planned' as const,
        planned_minutes: 60,
        actual_minutes: null,
        moved_to_block_id: null,
      },
    ],
  }
  it('today goes to tomorrow after the cutoff, a past day goes to today', () => {
    const today = { ...base, day_key: '2026-11-17', is_today: true, blocks: [...base.blocks] }
    expect(carryOverTarget(today, '2026-11-17', '19:00')).toBeNull()
    expect(carryOverTarget(today, '2026-11-17', '21:00')).toEqual({ to: '2026-11-18', count: 1 })
    const past = { ...base, day_key: '2026-11-16', is_today: false, blocks: [...base.blocks] }
    expect(carryOverTarget(past, '2026-11-17', '09:00')).toEqual({ to: '2026-11-17', count: 1 })
    const future = { ...base, day_key: '2026-11-18', is_today: false, blocks: [...base.blocks] }
    expect(carryOverTarget(future, '2026-11-17', '09:00')).toBeNull()
    expect(
      carryOverTarget({ ...past, exists: false, blocks: [] }, '2026-11-17', '09:00'),
    ).toBeNull()
    const brk = { ...base.blocks[0], kind: 'break' as const }
    expect(carryOverTarget({ ...past, blocks: [brk] }, '2026-11-17', '09:00')).toBeNull()
    // a partial block that already overran its planned time has nothing to carry
    const overran = { ...base.blocks[0], status: 'partial' as const, actual_minutes: 66 }
    expect(carryOverTarget({ ...past, blocks: [overran] }, '2026-11-17', '09:00')).toBeNull()
    const halfDone = { ...base.blocks[0], status: 'partial' as const, actual_minutes: 20 }
    expect(carryOverTarget({ ...past, blocks: [halfDone] }, '2026-11-17', '09:00')).toEqual({
      to: '2026-11-17',
      count: 1,
    })
    expect(carryableBlocks([{ ...halfDone, moved_to_block_id: 3 }])).toBe(0)
  })

  it('partial blocks can be moved until carried over, and undo is refused after', () => {
    const partial = {
      status: 'partial' as const,
      kind: 'focus' as const,
      track_key: 'x',
      moved_to_block_id: null,
    }
    expect(canMove(partial)).toBe(true)
    expect(canUndo(partial)).toBe(true)
    const carried = { ...partial, moved_to_block_id: 9 }
    expect(canMove(carried)).toBe(false)
    expect(canUndo(carried)).toBe(false)
    expect(canMove({ ...partial, kind: 'break', track_key: null })).toBe(false)
  })
})
