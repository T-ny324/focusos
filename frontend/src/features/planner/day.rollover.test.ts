import { describe, expect, it } from 'vitest'
import { carryOverVisible, lateSuggestion, logicalMinutes, nowMarkerIndex } from './day'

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
      blocks: [{ kind: 'focus', status: 'planned' }],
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
