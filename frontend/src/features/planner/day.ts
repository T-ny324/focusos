/** Pure helpers for the day-plan (Today) view. No React, no DOM. Unit-tested in day.test.ts. */
import { DEFAULT_ROLLOVER_HOUR, parseHHMM } from '@/lib/time'
import { hhmm, isWorkKind, shiftDayKey } from './plan'
import type {
  BlockKind,
  BlockStatus,
  BlockTopicOut,
  Coverage,
  DayBlockOut,
  DayPlanView,
  DueItemSummary,
  EffectiveWindow,
  PlanSource,
} from './types'

/** Mirrors backend `LATE_GRACE_MINUTES`. */
export const LATE_GRACE_MINUTES = 15
export const NOTES_PREVIEW_MAX = 120

export function tomorrowKey(dayKey: string): string {
  return shiftDayKey(dayKey, 1)
}

/**
 * Minutes of a wall-clock time inside the logical day: times before the 04:00 rollover belong to
 * the END of the day (00:28 → 24:28), mirroring the backend's `_logical_minute`.
 */
export function logicalMinutes(value: string): number {
  const m = parseHHMM(hhmm(value))
  return m < DEFAULT_ROLLOVER_HOUR * 60 ? m + 24 * 60 : m
}

/** Minutes since midnight of a Date's local wall clock → "HH:MM". */
export function nowHHMM(date: Date): string {
  return `${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`
}

/** Index of the last block whose start <= now (the now-marker goes after it); -1 = before all. */
export function nowMarkerIndex(blocks: { start_time: string }[], now: string): number {
  const n = logicalMinutes(now)
  let idx = -1
  for (let i = 0; i < blocks.length; i++) {
    if (logicalMinutes(blocks[i].start_time) <= n) idx = i
  }
  return idx
}

/** First line of the notes, cut to `max` chars with an ellipsis; null when empty. */
export function notesPreview(notes: string | null, max = NOTES_PREVIEW_MAX): string | null {
  if (!notes) return null
  const first = notes.split('\n').find((l) => l.trim() !== '')
  if (first === undefined) return null
  const line = first.trim()
  return line.length > max ? `${line.slice(0, max - 1).trimEnd()}…` : line
}

/** True when the preview hides something (more lines or truncated). */
export function notesHaveMore(notes: string | null, max = NOTES_PREVIEW_MAX): boolean {
  if (!notes) return false
  const lines = notes.split('\n').filter((l) => l.trim() !== '')
  return lines.length > 1 || (lines[0]?.trim().length ?? 0) > max
}

type LateBlock = Pick<
  DayBlockOut,
  'id' | 'start_time' | 'end_time' | 'status' | 'optional' | 'action'
>

/** The block "we are in": the current one, else the last that started before now. */
function referenceBlock<T extends LateBlock>(
  blocks: T[],
  currentId: number | null,
  now: string,
): { block: T; index: number } | null {
  const byId = currentId === null ? -1 : blocks.findIndex((b) => b.id === currentId)
  const index = byId >= 0 ? byId : nowMarkerIndex(blocks, now)
  return index >= 0 ? { block: blocks[index], index } : null
}

/**
 * "Running late" suggestion: today, the reference block is still planned/active and now is more than
 * 15 min past its end, and optional planned blocks remain later in the day. Returns the titles of
 * those optional blocks (or null). Suggestion only; nothing changes automatically.
 */
export function lateSuggestion(
  view: { is_today: boolean; current_block_id: number | null; blocks: LateBlock[] },
  now: string,
): string[] | null {
  if (!view.is_today) return null
  const ref = referenceBlock(view.blocks, view.current_block_id, now)
  if (!ref) return null
  const { block } = ref
  if (block.status !== 'planned' && block.status !== 'active') return null
  if (logicalMinutes(now) <= logicalMinutes(block.end_time) + LATE_GRACE_MINUTES) return null
  const refStart = logicalMinutes(block.start_time)
  const optional = view.blocks.filter(
    (b) =>
      b.optional &&
      b.status === 'planned' &&
      b.id !== block.id &&
      logicalMinutes(b.start_time) >= refStart,
  )
  return optional.length > 0 ? optional.map((b) => b.action) : null
}

export function lateSuggestionText(titles: string[]): string {
  return `Running late — consider skipping the optional blocks: ${titles.join(', ')}`
}

/** Mirrors the backend's MIN_REMAINDER_MINUTES: a partial block with less left is not carried. */
export const MIN_REMAINDER_MINUTES = 5

export type CarryableBlock = Pick<
  DayBlockOut,
  'kind' | 'status' | 'planned_minutes' | 'actual_minutes' | 'moved_to_block_id'
>

/**
 * Work-kind blocks a carry-over would move: planned ones, and partial ones with at least 5
 * minutes of their planned time left that were not carried over already.
 */
export function carryableBlocks(blocks: CarryableBlock[]): number {
  return blocks.filter((b) => {
    if (!isWorkKind(b.kind) || b.moved_to_block_id !== null) return false
    if (b.status === 'planned') return true
    if (b.status !== 'partial') return false
    return b.planned_minutes - (b.actual_minutes ?? 0) >= MIN_REMAINDER_MINUTES
  }).length
}

/** The time after which unfinished work should be carried over: plan hard stop, else window end. */
export function carryOverCutoff(view: Pick<DayPlanView, 'hard_stop' | 'window'>): string {
  return hhmm(view.hard_stop ?? view.window.end)
}

export function carryOverVisible(
  view: Pick<DayPlanView, 'is_today' | 'exists' | 'hard_stop' | 'window'> & {
    blocks: CarryableBlock[]
  },
  now: string,
): boolean {
  if (!view.is_today || !view.exists) return false
  if (logicalMinutes(now) < logicalMinutes(carryOverCutoff(view))) return false
  return carryableBlocks(view.blocks) > 0
}

/** "Moved 3 block(s) to Wed 18 Nov · couldn't place 1". `dayLabel` is the formatted target day. */
export function carryOverSummary(
  movedCount: number,
  unmovedCount: number,
  dayLabel: string,
): string {
  const base = `Moved ${movedCount} block(s) to ${dayLabel}`
  return unmovedCount > 0 ? `${base} · couldn't place ${unmovedCount}` : base
}

/** "Due today: 5 · scheduled 3 · covered 1". */
export function coverageLine(coverage: Coverage, isToday: boolean): string {
  return `Due ${isToday ? 'today' : 'on this day'}: ${coverage.due_items_total} · scheduled ${coverage.scheduled} · covered ${coverage.covered}`
}

/** "+2d overdue" for an overdue item, '' otherwise. */
export function overdueLabel(item: Pick<DueItemSummary, 'days_overdue'>): string {
  return item.days_overdue > 0 ? `+${item.days_overdue}d overdue` : ''
}

/** Blocks an unscheduled item can be added to: planned work-kind blocks, labelled "HH:MM title". */
export function addItemTargets(
  blocks: Pick<DayBlockOut, 'id' | 'kind' | 'status' | 'start_time' | 'action' | 'track_key'>[],
): { value: string; label: string }[] {
  return blocks
    .filter((b) => b.status === 'planned' && isWorkKind(b.kind))
    .map((b) => ({ value: String(b.id), label: `${hhmm(b.start_time)} ${b.action}` }))
}

/** "3 items · 1 covered", "1 item"; null when there are none. */
export function itemsLabel(items: { covered: boolean }[]): string | null {
  if (items.length === 0) return null
  const covered = items.filter((i) => i.covered).length
  const base = `${items.length} item${items.length === 1 ? '' : 's'}`
  return covered > 0 ? `${base} · ${covered} covered` : base
}

export function sessionsLabel(count: number): string | null {
  return count > 0 ? `${count} tutor session${count === 1 ? '' : 's'}` : null
}

/** "Hashing · L2". */
export function topicChip(topic: Pick<BlockTopicOut, 'name' | 'level'>): string {
  return `${topic.name} · L${topic.level}`
}

/** "09:00–18:00" plus a hint when the window comes from prefs rather than the plan. */
export function windowLine(window: EffectiveWindow): string {
  return `${hhmm(window.start)}–${hhmm(window.end)}${window.from_plan ? '' : ' (default window)'}`
}

const SOURCE_TAGS: Record<PlanSource, string | null> = {
  chat: 'chat',
  carryover: 'carryover',
  manual: 'manual',
  rule: 'rule',
  agent: 'agent',
}

export function sourceTag(source: PlanSource | null): string | null {
  return source ? SOURCE_TAGS[source] : null
}

/** Totals line: "240m planned · 90m done". */
export function totalsLine(totals: { planned_minutes: number; done_minutes: number }): string {
  return `${totals.planned_minutes}m planned · ${totals.done_minutes}m done`
}

/** Kind tag text; none for the default `focus` kind. */
export function kindTag(kind: BlockKind): string | null {
  return kind === 'focus' ? null : kind
}

/** "30m" or "20 / 30m" once an actual is known on a started block. */
export function minutesLabel(b: {
  planned_minutes: number
  actual_minutes: number | null
  status: BlockStatus
}): string {
  if (b.actual_minutes !== null && b.status !== 'planned') {
    return `${b.actual_minutes} / ${b.planned_minutes}m`
  }
  return `${b.planned_minutes}m`
}

type ActionBlock = Pick<DayBlockOut, 'status' | 'kind' | 'track_key' | 'moved_to_block_id'>

/** Start needs a planned block with a track (backend: trackless blocks are 409). */
export function canStart(b: ActionBlock): boolean {
  return b.status === 'planned' && b.track_key !== null && isWorkKind(b.kind)
}

export function canDone(b: ActionBlock): boolean {
  return b.status === 'planned' || b.status === 'active'
}

export function canPartial(b: ActionBlock): boolean {
  return (b.status === 'planned' && canStart(b)) || b.status === 'active'
}

export function canSkip(b: ActionBlock): boolean {
  return b.status === 'planned'
}

/** Planned work blocks (no track needed: admin blocks have none), and partial ones whose
 * remainder has not been carried over yet. */
export function canMove(b: ActionBlock): boolean {
  const work = isWorkKind(b.kind)
  return (
    work && (b.status === 'planned' || (b.status === 'partial' && b.moved_to_block_id === null))
  )
}

/** Undo is refused by the backend once a partial block's remainder was carried over. */
export function canUndo(b: ActionBlock): boolean {
  if (b.moved_to_block_id !== null) return false
  return b.status === 'done' || b.status === 'partial' || b.status === 'skipped'
}

/**
 * Where a one-tap carry-over of this day's leftovers should go: today after the cutoff →
 * tomorrow; a past day with leftovers → today (the next-morning flow). Null = no banner.
 */
export function carryOverTarget(
  view: Pick<DayPlanView, 'day_key' | 'is_today' | 'exists' | 'hard_stop' | 'window'> & {
    blocks: CarryableBlock[]
  },
  today: string,
  now: string,
): { to: string; count: number } | null {
  if (!view.exists) return null
  const count = carryableBlocks(view.blocks)
  if (count === 0) return null
  if (view.is_today) {
    return logicalMinutes(now) >= logicalMinutes(carryOverCutoff(view))
      ? { to: tomorrowKey(view.day_key), count }
      : null
  }
  return view.day_key < today ? { to: today, count } : null
}

/** Whether the block's slot is already over/greyed: after the hard stop or finished-but-moved. */
export function isMuted(b: Pick<DayBlockOut, 'status' | 'after_hard_stop'>): boolean {
  return b.status === 'moved' || b.after_hard_stop
}
