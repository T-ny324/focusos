import { describe, expect, it } from 'vitest'
import {
  addItemTargets,
  canDone,
  canMove,
  canPartial,
  canSkip,
  canStart,
  canUndo,
  carryOverSummary,
  carryOverVisible,
  coverageLine,
  itemsLabel,
  kindTag,
  lateSuggestion,
  notesHaveMore,
  notesPreview,
  nowMarkerIndex,
  overdueLabel,
  tomorrowKey,
  topicChip,
  totalsLine,
  windowLine,
} from './day'
import type { DayBlockOut } from './types'

function blk(over: Partial<DayBlockOut> = {}): DayBlockOut {
  return {
    id: 1,
    plan_id: 1,
    order: 0,
    start_time: '09:00:00',
    end_time: '10:00:00',
    planned_minutes: 60,
    track_key: 'probability',
    action: 'Probability drill',
    place: null,
    kind: 'focus',
    preset: null,
    status: 'planned',
    skip_reason: null,
    skip_note: null,
    session_id: null,
    actual_minutes: null,
    review_item_ids: [],
    implementation_intention: '',
    learning_track: null,
    mode: null,
    notes: null,
    optional: false,
    priority: 2,
    status_note: null,
    moved_to_block_id: null,
    actual_start: null,
    actual_end: null,
    external_id: null,
    topic_slugs: [],
    attempt_ids: [],
    topics: [],
    items: [],
    tutor_sessions: [],
    outside_window: false,
    after_hard_stop: false,
    ...over,
  }
}

const WINDOW = { start: '09:00:00', end: '18:00:00', from_plan: true }

describe('nowMarkerIndex', () => {
  const blocks = [
    { start_time: '09:00:00' },
    { start_time: '11:00:00' },
    { start_time: '14:00:00' },
  ]
  it('is -1 before the first block', () => expect(nowMarkerIndex(blocks, '08:30')).toBe(-1))
  it('sits after the last started block', () => {
    expect(nowMarkerIndex(blocks, '09:00')).toBe(0)
    expect(nowMarkerIndex(blocks, '12:00')).toBe(1)
    expect(nowMarkerIndex(blocks, '23:00')).toBe(2)
  })
  it('handles an empty day', () => expect(nowMarkerIndex([], '12:00')).toBe(-1))
})

describe('notesPreview', () => {
  it('returns null for empty notes', () => {
    expect(notesPreview(null)).toBeNull()
    expect(notesPreview(' \n ')).toBeNull()
  })
  it('takes the first non-empty line', () => expect(notesPreview('\nfirst\nsecond')).toBe('first'))
  it('truncates to the limit with an ellipsis', () => {
    const out = notesPreview('x'.repeat(200))
    expect(out?.length).toBe(120)
    expect(out?.endsWith('…')).toBe(true)
  })
  it('knows when there is more to show', () => {
    expect(notesHaveMore('one')).toBe(false)
    expect(notesHaveMore('one\ntwo')).toBe(true)
    expect(notesHaveMore('x'.repeat(130))).toBe(true)
  })
})

describe('lateSuggestion', () => {
  const opt = blk({
    id: 3,
    start_time: '12:00:00',
    end_time: '12:30:00',
    optional: true,
    action: 'Extra',
  })
  const view = (blocks: DayBlockOut[], current: number | null = 1, isToday = true) => ({
    is_today: isToday,
    blocks,
    current_block_id: current,
  })
  const base = blk({ id: 1, end_time: '10:00:00' })
  it('suggests optional blocks once 15 min past the end', () => {
    expect(lateSuggestion(view([base, opt]), '10:16')).toEqual(['Extra'])
  })
  it('waits for the grace period', () => {
    expect(lateSuggestion(view([base, opt]), '10:15')).toBeNull()
  })
  it('needs a planned/active reference and later optional planned blocks', () => {
    expect(lateSuggestion(view([{ ...base, status: 'done' }, opt]), '11:00')).toBeNull()
    expect(lateSuggestion(view([base, { ...opt, status: 'skipped' }]), '11:00')).toBeNull()
    expect(lateSuggestion(view([base]), '11:00')).toBeNull()
  })
  it('falls back to the last started block when nothing is current', () => {
    expect(lateSuggestion(view([base, opt], null), '10:30')).toEqual(['Extra'])
  })
  it('is only for today', () => {
    expect(lateSuggestion(view([base, opt], 1, false), '11:00')).toBeNull()
  })
})

describe('carryOver', () => {
  const view = (over = {}) => ({
    is_today: true,
    exists: true,
    blocks: [blk()],
    hard_stop: null as string | null,
    window: WINDOW,
    ...over,
  })
  it('shows after the window end when work remains', () => {
    expect(carryOverVisible(view(), '17:59')).toBe(false)
    expect(carryOverVisible(view(), '18:00')).toBe(true)
  })
  it('prefers the plan hard stop', () => {
    expect(carryOverVisible(view({ hard_stop: '20:30:00' }), '19:00')).toBe(false)
    expect(carryOverVisible(view({ hard_stop: '20:30:00' }), '20:30')).toBe(true)
  })
  it('needs unfinished work-kind blocks', () => {
    expect(carryOverVisible(view({ blocks: [blk({ status: 'done' })] }), '19:00')).toBe(false)
    expect(
      carryOverVisible(view({ blocks: [blk({ kind: 'meal', track_key: null })] }), '19:00'),
    ).toBe(false)
    expect(carryOverVisible(view({ blocks: [blk({ status: 'partial' })] }), '19:00')).toBe(true)
  })
  it('is only for today with a plan', () => {
    expect(carryOverVisible(view({ is_today: false }), '19:00')).toBe(false)
    expect(carryOverVisible(view({ exists: false }), '19:00')).toBe(false)
  })
  it('summarises', () => {
    expect(carryOverSummary(3, 0, 'Wed 18 Nov')).toBe('Moved 3 block(s) to Wed 18 Nov')
    expect(carryOverSummary(2, 1, 'Wed 18 Nov')).toBe(
      "Moved 2 block(s) to Wed 18 Nov · couldn't place 1",
    )
  })
})

describe('coverage helpers', () => {
  const cov = { due_items_total: 5, scheduled: 3, covered: 1, unscheduled: [] }
  it('coverageLine', () => {
    expect(coverageLine(cov, true)).toBe('Due today: 5 · scheduled 3 · covered 1')
    expect(coverageLine(cov, false)).toBe('Due on this day: 5 · scheduled 3 · covered 1')
  })
  it('overdueLabel', () => {
    expect(overdueLabel({ days_overdue: 2 })).toBe('+2d overdue')
    expect(overdueLabel({ days_overdue: 0 })).toBe('')
  })
  it('addItemTargets lists planned work blocks only', () => {
    const targets = addItemTargets([
      blk({ id: 1 }),
      blk({ id: 2, status: 'done' }),
      blk({ id: 3, kind: 'break', track_key: null }),
      blk({ id: 4, start_time: '14:30:00', action: 'Code' }),
    ])
    expect(targets).toEqual([
      { value: '1', label: '09:00 Probability drill' },
      { value: '4', label: '14:30 Code' },
    ])
  })
})

describe('labels', () => {
  it('itemsLabel', () => {
    expect(itemsLabel([])).toBeNull()
    expect(itemsLabel([{ covered: false }])).toBe('1 item')
    expect(itemsLabel([{ covered: true }, { covered: false }, { covered: false }])).toBe(
      '3 items · 1 covered',
    )
  })
  it('topicChip', () => expect(topicChip({ name: 'Hashing', level: 2 })).toBe('Hashing · L2'))
  it('windowLine', () => {
    expect(windowLine(WINDOW)).toBe('09:00–18:00')
    expect(windowLine({ ...WINDOW, from_plan: false })).toBe('09:00–18:00 (default window)')
  })
  it('kindTag', () => {
    expect(kindTag('focus')).toBeNull()
    expect(kindTag('meal')).toBe('meal')
  })
  it('totalsLine and tomorrowKey', () => {
    expect(totalsLine({ planned_minutes: 240, done_minutes: 90 })).toBe('240m planned · 90m done')
    expect(tomorrowKey('2026-11-30')).toBe('2026-12-01')
  })
})

describe('action predicates', () => {
  it('planned work block', () => {
    const b = blk()
    expect([canStart(b), canDone(b), canPartial(b), canSkip(b), canMove(b), canUndo(b)]).toEqual([
      true,
      true,
      true,
      true,
      true,
      false,
    ])
  })
  it('planned non-work block: done and skip only', () => {
    const b = blk({ kind: 'break', track_key: null })
    expect([canStart(b), canDone(b), canPartial(b), canSkip(b), canMove(b)]).toEqual([
      false,
      true,
      false,
      true,
      false,
    ])
  })
  it('planned admin block without a track: done, skip and move, but no start', () => {
    const b = blk({ kind: 'admin', track_key: null })
    expect([canStart(b), canDone(b), canPartial(b), canSkip(b), canMove(b)]).toEqual([
      false,
      true,
      false,
      true,
      true,
    ])
  })
  it('active: done/partial', () => {
    const b = blk({ status: 'active' })
    expect([canStart(b), canDone(b), canPartial(b), canSkip(b)]).toEqual([false, true, true, false])
  })
  it('finished blocks undo; moved has nothing', () => {
    for (const status of ['done', 'partial', 'skipped'] as const) {
      expect(canUndo(blk({ status }))).toBe(true)
    }
    const m = blk({ status: 'moved' })
    expect([canStart(m), canDone(m), canSkip(m), canUndo(m)]).toEqual([false, false, false, false])
  })
})
