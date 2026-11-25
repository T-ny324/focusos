import { describe, expect, it } from 'vitest'
import {
  blockMinutes,
  countByStatus,
  defaultBlockMinutes,
  draftSummary,
  replaceDialogTitle,
  reviewDueLabel,
  intentionText,
  isDirty,
  isEditable,
  isReplaceableConflict,
  mergeServer,
  nextStartTime,
  overlaps,
  reviewItemsLabel,
  rowFromBlock,
  shiftDayKey,
  sumByTier,
  toBlockIn,
  validateRows,
  type EditorRow,
} from './plan'
import type { BlockOut, PlanOut } from './types'

function block(over: Partial<BlockOut> = {}): BlockOut {
  return {
    id: 1,
    plan_id: 1,
    order: 0,
    start_time: '09:00:00',
    end_time: '10:00:00',
    planned_minutes: 60,
    track_key: 'probability',
    action: 'Q1-Q5',
    place: null,
    kind: 'focus',
    preset: null,
    status: 'planned',
    skip_reason: null,
    skip_note: null,
    session_id: null,
    actual_minutes: null,
    review_item_ids: [],
    implementation_intention: 'At 09:00 I will Q1-Q5',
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
    ...over,
  }
}

function plan(blocks: BlockOut[], available = 480): PlanOut {
  return {
    id: 1,
    day_key: '2026-10-26',
    status: 'draft',
    source: 'manual',
    available_minutes: available,
    planned_minutes: 0,
    blocks,
    created_at: '',
    updated_at: '',
    summary: null,
    work_window_start: null,
    hard_stop: null,
    deferred_notes: null,
    revision: 0,
  }
}

describe('blockMinutes', () => {
  it('measures and clamps', () => {
    expect(blockMinutes('09:00', '10:30')).toBe(90)
    expect(blockMinutes('09:00:00', '09:00:00')).toBe(0)
    expect(blockMinutes('10:00', '09:00')).toBe(0)
  })
})

describe('overlaps', () => {
  it('finds overlapping pairs but not touching ones', () => {
    const rows = [
      { start: '09:00', end: '10:00' },
      { start: '10:00', end: '11:00' },
      { start: '10:30', end: '11:30' },
    ]
    expect(overlaps(rows)).toEqual([[1, 2]])
  })
  it('ignores invalid ranges and works regardless of order', () => {
    expect(
      overlaps([
        { start: '11:00', end: '12:00' },
        { start: '09:00', end: '09:00' },
        { start: '11:30', end: '12:30' },
      ]),
    ).toEqual([[0, 2]])
  })
})

describe('sumByTier', () => {
  const tracks = [
    { key: 'a', tier: 1, default_preset: 'deepwork' as const },
    { key: 'b', tier: 2, default_preset: 'free' as const },
  ]
  it('sums minutes per tier and skips unknown tracks', () => {
    const out = sumByTier(
      [
        { start: '09:00', end: '10:00', track_key: 'a' },
        { start: '10:00', end: '10:30', track_key: 'a' },
        { start: '11:00', end: '11:45', track_key: 'b' },
        { start: '12:00', end: '13:00', track_key: 'zzz' },
      ],
      tracks,
    )
    expect(out).toEqual({ 1: 90, 2: 45, 3: 0 })
  })
})

describe('nextStartTime', () => {
  it('uses the latest valid end, else the window start', () => {
    expect(nextStartTime([], '08:30:00')).toBe('08:30')
    expect(
      nextStartTime(
        [
          { start: '09:00', end: '10:15' },
          { start: '08:00', end: '08:45' },
        ],
        '08:00',
      ),
    ).toBe('10:15')
    expect(nextStartTime([{ start: '10:00', end: '09:00' }], '08:00')).toBe('08:00')
  })
})

describe('intentionText', () => {
  it('mirrors the backend phrasing', () => {
    expect(intentionText({ start: '09:00:00', action: 'do Q1', place: 'desk' })).toBe(
      'At 09:00 I will do Q1 at desk',
    )
    expect(intentionText({ start: '09:00', action: ' ', place: '  ' })).toBe('At 09:00 I will …')
  })
})

describe('isEditable / defaultBlockMinutes', () => {
  it('only planned blocks are editable', () => {
    expect(isEditable('planned')).toBe(true)
    expect(isEditable('active')).toBe(false)
    expect(isEditable('skipped')).toBe(false)
  })
  it('uses preset work minutes with a 50 fallback', () => {
    const presets = { pomodoro: { work: 25 }, deepwork: { work: 52 } }
    expect(defaultBlockMinutes({ key: 'x', tier: 1, default_preset: 'pomodoro' }, presets)).toBe(25)
    expect(defaultBlockMinutes({ key: 'x', tier: 1, default_preset: 'deepwork' }, presets)).toBe(52)
    expect(defaultBlockMinutes({ key: 'x', tier: 1, default_preset: 'free' }, presets)).toBe(50)
    expect(defaultBlockMinutes(undefined, undefined)).toBe(50)
  })
})

describe('toBlockIn', () => {
  it('keeps ids, trims text and nulls blanks', () => {
    const row: EditorRow = {
      ...rowFromBlock(block({ id: 7 })),
      action: '  hi ',
      place: ' ',
      preset: '',
    }
    expect(toBlockIn(row)).toMatchObject({
      id: 7,
      start_time: '09:00',
      end_time: '10:00',
      action: 'hi',
      place: null,
      preset: null,
    })
  })
})

describe('validateRows / isDirty', () => {
  it('flags the first bad row', () => {
    const ok = rowFromBlock(block())
    expect(validateRows([ok])).toBeNull()
    expect(validateRows([ok, { ...ok, action: ' ' }])).toMatch(/Row 2/)
    expect(validateRows([{ ...ok, end: '09:00' }])).toMatch(/end must be after/)
  })
  it('requires a track only for study, review and habit rows', () => {
    const ok = rowFromBlock(block())
    expect(validateRows([{ ...ok, track_key: '' }])).toMatch(/choose a track/)
    expect(validateRows([{ ...ok, track_key: '', kind: 'review' }])).toMatch(/choose a track/)
    // the backend files project rows on `projects` and admin rows on no track
    expect(validateRows([{ ...ok, track_key: '', kind: 'project' }])).toBeNull()
    expect(validateRows([{ ...ok, track_key: '', kind: 'admin' }])).toBeNull()
    expect(validateRows([{ ...ok, track_key: '', kind: 'meal' }])).toBeNull()
  })
  it('round-trips trackless blocks and the new fields', () => {
    const row = rowFromBlock(
      block({
        track_key: null,
        kind: 'break',
        notes: 'n',
        optional: true,
        priority: 1,
        learning_track: 'fin',
      }),
    )
    expect(row.track_key).toBe('')
    expect(toBlockIn(row)).toMatchObject({
      track_key: null,
      notes: 'n',
      optional: true,
      priority: 1,
      learning_track: 'fin',
    })
  })
  it('detects edits against the server plan', () => {
    const p = plan([block()])
    const rows = [rowFromBlock(block())]
    expect(isDirty(rows, 480, p)).toBe(false)
    expect(isDirty([{ ...rows[0], action: 'other' }], 480, p)).toBe(true)
    expect(isDirty(rows, 300, p)).toBe(true)
    expect(isDirty([], null, null)).toBe(false)
  })
})

describe('mergeServer', () => {
  it('replaces wholesale when clean', () => {
    const rows = mergeServer([], [block({ id: 3 })], false)
    expect(rows.map((r) => r.id)).toEqual([3])
  })
  it('keeps edits, refreshes status and appends new server blocks when dirty', () => {
    const edited: EditorRow = { ...rowFromBlock(block({ id: 1 })), action: 'edited' }
    const merged = mergeServer(
      [edited],
      [block({ id: 1, status: 'done', actual_minutes: 40 }), block({ id: 2, action: 'new' })],
      true,
    )
    expect(merged[0]).toMatchObject({ action: 'edited', status: 'done', actual_minutes: 40 })
    expect(merged[1].id).toBe(2)
  })
})

describe('countByStatus / shiftDayKey', () => {
  it('counts statuses', () => {
    expect(countByStatus([{ status: 'done' }, { status: 'done' }, { status: 'skipped' }])).toEqual({
      planned: 0,
      active: 0,
      done: 2,
      partial: 0,
      skipped: 1,
      moved: 0,
    })
  })
  it('shifts across month and year boundaries', () => {
    expect(shiftDayKey('2026-10-31', 1)).toBe('2026-11-01')
    expect(shiftDayKey('2027-01-01', -1)).toBe('2026-12-31')
  })
})

describe('draft helpers', () => {
  it('isReplaceableConflict', () => {
    expect(
      isReplaceableConflict(
        'a plan for 2026-10-29 already exists; pass replace=true to regenerate it',
      ),
    ).toBe(true)
    expect(isReplaceableConflict('the plan for 2026-10-29 is in progress; edit it instead')).toBe(
      false,
    )
    expect(isReplaceableConflict('nope')).toBe(false)
  })
  it('draftSummary', () => {
    expect(draftSummary(1, 25)).toBe('Draft: 1 block, 25 min')
    expect(draftSummary(4, 150)).toBe('Draft: 4 blocks, 150 min')
  })
  it('draftSummary with unplaced items and dropped minutes', () => {
    expect(draftSummary(3, 90, ['Mock exam', 'Read paper'])).toBe(
      "Draft: 3 blocks, 90 min · couldn't place: Mock exam; Read paper",
    )
    expect(draftSummary(3, 90, [], 20)).toBe(
      'Draft: 3 blocks, 90 min · 20 min dropped (over budget)',
    )
    expect(draftSummary(1, 25, ['A'], 5)).toBe(
      "Draft: 1 block, 25 min · couldn't place: A · 5 min dropped (over budget)",
    )
  })
  it('replaceDialogTitle depends on the conflict', () => {
    expect(
      replaceDialogTitle(
        'a manual plan for 2026-10-29 already exists; pass replace=true to regenerate it',
      ),
    ).toBe('Replace your manual plan?')
    expect(
      replaceDialogTitle(
        'a rule-generated draft for 2026-10-29 already exists; pass replace=true to regenerate it',
      ),
    ).toBe('Replace the current draft?')
    expect(
      isReplaceableConflict(
        'a manual plan for 2026-10-29 already exists; pass replace=true to regenerate it',
      ),
    ).toBe(true)
  })
  it('reviewDueLabel', () => {
    expect(reviewDueLabel(undefined)).toBeNull()
    expect(reviewDueLabel(0)).toBe('none due')
    expect(reviewDueLabel(7)).toBe('7 due now')
  })
  it('reviewItemsLabel', () => {
    expect(reviewItemsLabel('review', [1, 2])).toBe('2 items')
    expect(reviewItemsLabel('review', [1])).toBe('1 item')
    expect(reviewItemsLabel('focus', [1])).toBeNull()
  })
})
