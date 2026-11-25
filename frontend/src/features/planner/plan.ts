/** Pure helpers for the plan editor (no React, no DOM). Unit-tested in plan.test.ts. */
import type {
  BlockIn,
  BlockKind,
  BlockOut,
  BlockStatus,
  PlanOut,
  PresetKind,
  TutorSessionMode,
} from './types'

/** Work kinds (backend `WORK_BLOCK_KINDS`): planned work that can start a focus session when it
 * has a track. */
const WORK_KINDS: readonly BlockKind[] = ['focus', 'review', 'habit', 'admin', 'project']

export function isWorkKind(kind: BlockKind): boolean {
  return WORK_KINDS.includes(kind)
}

/** Kinds the editor must give a track. The backend files project rows on the `projects` track and
 * admin rows on no track when none is chosen, so only these are rejected without one. */
const TRACK_REQUIRED_KINDS: readonly BlockKind[] = ['focus', 'review', 'habit']

export function needsTrack(kind: BlockKind): boolean {
  return TRACK_REQUIRED_KINDS.includes(kind)
}

export type Tier = 1 | 2 | 3

/** Minimal track shape the helpers need (structurally compatible with tracks' `Track`). */
export interface TrackLike {
  key: string
  tier: number
  default_preset: PresetKind
}

/** "09:30:00" | "09:30" → "09:30". */
export function hhmm(value: string): string {
  return value.slice(0, 5)
}

function toMinutes(value: string): number {
  const [h, m] = value.split(':').map(Number)
  return (h || 0) * 60 + (m || 0)
}

function fromMinutes(total: number): string {
  const m = Math.max(0, Math.min(23 * 60 + 59, total))
  return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`
}

/** Minutes between two wall-clock times; 0 when end is not after start. */
export function blockMinutes(start: string, end: string): number {
  return Math.max(0, toMinutes(end) - toMinutes(start))
}

/** Index pairs [i, j] (i < j) whose time ranges overlap. Touching ranges (end == start) do not. */
export function overlaps(blocks: { start: string; end: string }[]): [number, number][] {
  const pairs: [number, number][] = []
  for (let i = 0; i < blocks.length; i++) {
    for (let j = i + 1; j < blocks.length; j++) {
      const a = blocks[i]
      const b = blocks[j]
      if (blockMinutes(a.start, a.end) === 0 || blockMinutes(b.start, b.end) === 0) continue
      if (toMinutes(a.start) < toMinutes(b.end) && toMinutes(b.start) < toMinutes(a.end)) {
        pairs.push([i, j])
      }
    }
  }
  return pairs
}

/** Planned minutes per tier. Blocks on unknown tracks are not counted. */
export function sumByTier(
  blocks: { start: string; end: string; track_key: string | null }[],
  tracks: TrackLike[],
): Record<Tier, number> {
  const out: Record<Tier, number> = { 1: 0, 2: 0, 3: 0 }
  const byKey = new Map(tracks.map((t) => [t.key, t]))
  for (const b of blocks) {
    const tier = b.track_key ? byKey.get(b.track_key)?.tier : undefined
    if (tier === 1 || tier === 2 || tier === 3) out[tier] += blockMinutes(b.start, b.end)
  }
  return out
}

/** Where a new block should start: the latest end among valid blocks, else the window start. */
export function nextStartTime(
  blocks: { start: string; end: string }[],
  windowStart: string,
): string {
  let latest = -1
  for (const b of blocks) {
    if (blockMinutes(b.start, b.end) > 0) latest = Math.max(latest, toMinutes(b.end))
  }
  return latest < 0 ? hhmm(windowStart) : fromMinutes(latest)
}

/** "At 09:00 I will <action> at <place>" (mirrors the backend helper). */
export function intentionText(block: {
  start: string
  action: string
  place?: string | null
}): string {
  const action = block.action.trim() || '…'
  const place = block.place?.trim()
  return `At ${hhmm(block.start)} I will ${action}${place ? ` at ${place}` : ''}`
}

/** Only planned blocks may change time/track; the backend keeps the rest as they are. */
export function isEditable(status: BlockStatus): boolean {
  return status === 'planned'
}

/** Work minutes of a track's default preset (fallback 50 for free / unknown). */
export function defaultBlockMinutes(
  track: TrackLike | undefined,
  presets: { pomodoro?: { work: number }; deepwork?: { work: number } } | undefined,
): number {
  const kind = track?.default_preset
  if (kind === 'pomodoro') return presets?.pomodoro?.work ?? 25
  if (kind === 'deepwork') return presets?.deepwork?.work ?? 50
  return 50
}

/** One editor row. `key` is client-side identity; `id` is null until saved. */
export interface EditorRow {
  key: string
  id: number | null
  start: string
  end: string
  /** '' = none (non-work kinds only). */
  track_key: string
  action: string
  place: string
  kind: BlockKind
  preset: PresetKind | ''
  review_item_ids: number[]
  // Round-tripped so a save never drops them.
  notes: string
  optional: boolean
  priority: number
  learning_track: string | null
  mode: TutorSessionMode | null
  // Server-owned, read-only in the editor.
  status: BlockStatus
  skip_reason: BlockOut['skip_reason']
  actual_minutes: number | null
}

export function rowFromBlock(b: BlockOut): EditorRow {
  return {
    key: `b${b.id}`,
    id: b.id,
    start: hhmm(b.start_time),
    end: hhmm(b.end_time),
    track_key: b.track_key ?? '',
    action: b.action,
    place: b.place ?? '',
    kind: b.kind,
    preset: b.preset ?? '',
    review_item_ids: b.review_item_ids,
    notes: b.notes ?? '',
    optional: b.optional,
    priority: b.priority,
    learning_track: b.learning_track,
    mode: b.mode,
    status: b.status,
    skip_reason: b.skip_reason,
    actual_minutes: b.actual_minutes,
  }
}

export function rowsFromBlocks(blocks: BlockOut[]): EditorRow[] {
  return blocks.map(rowFromBlock)
}

export function toBlockIn(row: EditorRow): BlockIn {
  return {
    id: row.id,
    start_time: row.start,
    end_time: row.end,
    track_key: row.track_key === '' ? null : row.track_key,
    action: row.action.trim(),
    place: row.place.trim() === '' ? null : row.place.trim(),
    kind: row.kind,
    preset: row.preset === '' ? null : row.preset,
    review_item_ids: row.review_item_ids,
    notes: row.notes.trim() === '' ? null : row.notes,
    optional: row.optional,
    priority: row.priority,
    learning_track: row.learning_track,
    mode: row.mode,
  }
}

/** First problem that would make the backend reject the save, or null. */
export function validateRows(rows: EditorRow[]): string | null {
  for (let i = 0; i < rows.length; i++) {
    const r = rows[i]
    if (!r.track_key && needsTrack(r.kind)) return `Row ${i + 1}: choose a track`
    if (r.action.trim() === '') return `Row ${i + 1}: write the specific action`
    if (!r.start || !r.end) return `Row ${i + 1}: set start and end`
    if (blockMinutes(r.start, r.end) < 1) return `Row ${i + 1}: end must be after start`
  }
  return null
}

/** Canonical string of what a save would send; equal strings ⇒ nothing to save. */
export function payloadSignature(rows: EditorRow[], available: number | null): string {
  return JSON.stringify({ blocks: rows.map(toBlockIn), available })
}

export function isDirty(
  rows: EditorRow[],
  available: number | null,
  plan: PlanOut | null,
): boolean {
  const base = rowsFromBlocks(plan?.blocks ?? [])
  return (
    payloadSignature(rows, available) !==
    payloadSignature(base, plan ? plan.available_minutes : null)
  )
}

/** Changes whenever the server's view of the plan changes (statuses included). */
export function planVersion(plan: PlanOut | null): string {
  if (!plan) return 'none'
  const blocks = plan.blocks.map((b) => `${b.id}:${b.status}:${b.actual_minutes ?? ''}`).join(',')
  return `${plan.id}|${plan.updated_at}|${blocks}`
}

/**
 * Fold a fresh server plan into the editor rows. Clean editor → replace wholesale. Dirty editor →
 * keep the user's edits, refresh server-owned fields (status, actual minutes) and append blocks the
 * server added (e.g. a 2-minute block) so nothing is silently lost.
 */
export function mergeServer(rows: EditorRow[], blocks: BlockOut[], dirty: boolean): EditorRow[] {
  if (!dirty) return rowsFromBlocks(blocks)
  const byId = new Map(blocks.map((b) => [b.id, b]))
  const known = new Set(rows.map((r) => r.id).filter((id): id is number => id !== null))
  const merged = rows.map((r) => {
    const b = r.id === null ? undefined : byId.get(r.id)
    return b
      ? { ...r, status: b.status, skip_reason: b.skip_reason, actual_minutes: b.actual_minutes }
      : r
  })
  return [...merged, ...blocks.filter((b) => !known.has(b.id)).map(rowFromBlock)]
}

export function countByStatus(rows: { status: BlockStatus }[]): Record<BlockStatus, number> {
  const out: Record<BlockStatus, number> = {
    planned: 0,
    active: 0,
    done: 0,
    partial: 0,
    skipped: 0,
    moved: 0,
  }
  for (const r of rows) out[r.status] += 1
  return out
}

/** Shift a "YYYY-MM-DD" key by whole days (calendar arithmetic, no timezone involved). */
export function shiftDayKey(dayKey: string, days: number): string {
  const [y, m, d] = dayKey.split('-').map(Number)
  const date = new Date(Date.UTC(y, m - 1, d + days))
  return date.toISOString().slice(0, 10)
}

/** First planned block in order (what "Start next" / "Skip" act on). */
export function firstPlanned(blocks: BlockOut[]): BlockOut | undefined {
  return blocks.find((b) => b.status === 'planned')
}

/** A 409 from /planner/generate means either "a draft exists" (replaceable) or "the day is in
 * progress" (not). Tell them apart by the server's message; anything unclear is treated as not
 * replaceable so we never offer to overwrite a day that has started. */
export function isReplaceableConflict(message: string): boolean {
  // Backend wording: "a manual plan for <day> already exists; pass replace=true to regenerate it",
  // "a rule-generated draft for <day> already exists; …" versus "the plan for <day> is in progress;
  // edit it instead".
  return /replace=true|already exists/i.test(message) && !/in progress/i.test(message)
}

/** "Draft: 5 blocks, 150 min · couldn't place: A; B · 20 min dropped (over budget)" */
export function draftSummary(
  blocks: number,
  minutes: number,
  unplaced: readonly string[] = [],
  droppedMinutes = 0,
): string {
  let out = `Draft: ${blocks} block${blocks === 1 ? '' : 's'}, ${minutes} min`
  if (unplaced.length > 0) out += ` · couldn't place: ${unplaced.join('; ')}`
  if (droppedMinutes > 0) out += ` · ${droppedMinutes} min dropped (over budget)`
  return out
}

/** Confirm-dialog title for a replaceable 409: a manual plan is more precious than a rule draft. */
export function replaceDialogTitle(message: string): string {
  return /manual/i.test(message) ? 'Replace your manual plan?' : 'Replace the current draft?'
}

/** Body text for the same dialog: say what will be lost. */
export function replaceDialogBody(message: string): string {
  return /manual/i.test(message)
    ? 'Your hand-written blocks for this day are overwritten by a new rule-based draft. This cannot be undone.'
    : 'The existing draft for this day is overwritten by a new rule-based one. Manual edits to the draft are lost.'
}

/** "3 items" / "1 item" for review blocks; null for the others. */
export function reviewItemsLabel(kind: string, ids: readonly number[]): string | null {
  if (kind !== 'review') return null
  return `${ids.length} item${ids.length === 1 ? '' : 's'}`
}

/** Live count shown on a review block: "4 due now" / "none due". */
export function reviewDueLabel(due: number | undefined): string | null {
  if (due === undefined) return null
  return due === 0 ? 'none due' : `${due} due now`
}
