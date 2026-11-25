/** Pure helpers for the stats radar (no React, no fetch). */
import type {
  SkillRadarAxis,
  SnapshotSummary,
  SnapshotValueOut,
  StatHistory,
  StatSourceIn,
} from './types'

const DAY_MS = 86_400_000

/** "YYYY-MM-DD" → whole days since the epoch (UTC, so DST never shifts a day). */
export function dayNumber(dayKey: string): number {
  const [y, m, d] = dayKey.split('-').map(Number)
  return Math.round(Date.UTC(y, m - 1, d) / DAY_MS)
}

export const DEFAULT_COMPARE_AGE_DAYS = 28
export const MIN_COMPARE_AGE_DAYS = 21

/**
 * Snapshot to compare against by default: the one closest to today − 28 days when any snapshot is
 * at least 21 days old, otherwise the oldest. Null when there are no snapshots.
 */
export function pickDefaultCompare(
  snapshots: readonly Pick<SnapshotSummary, 'id' | 'day_key' | 'taken_at'>[],
  todayDayKey: string,
): number | null {
  if (snapshots.length === 0) return null
  const today = dayNumber(todayDayKey)
  const byAge = [...snapshots].sort(
    (a, b) => dayNumber(a.day_key) - dayNumber(b.day_key) || a.taken_at.localeCompare(b.taken_at),
  )
  const hasOld = byAge.some((s) => today - dayNumber(s.day_key) >= MIN_COMPARE_AGE_DAYS)
  if (!hasOld) return byAge[0].id
  const target = today - DEFAULT_COMPARE_AGE_DAYS
  let best = byAge[0]
  for (const s of byAge) {
    // Strict `<` keeps the older snapshot on ties (byAge is oldest first).
    if (Math.abs(dayNumber(s.day_key) - target) < Math.abs(dayNumber(best.day_key) - target)) {
      best = s
    }
  }
  return best.id
}

export interface Delta {
  value: number
  sign: '+' | '−' | ''
}

/** now − then, rounded to 1 dp; null when either side has no data. Sign '' when unchanged. */
export function deltaOf(now: number | null, then: number | null): Delta | null {
  if (now === null || then === null) return null
  const value = Math.round((now - then) * 10) / 10
  return { value, sign: value > 0 ? '+' : value < 0 ? '−' : '' }
}

export function formatDelta(delta: Delta | null): string {
  if (!delta) return '—'
  return `${delta.sign}${Math.abs(delta.value).toFixed(1)}`
}

export function confidenceLabel(confidence: number): 'low' | 'med' | 'high' {
  if (confidence < 0.34) return 'low'
  if (confidence < 0.67) return 'med'
  return 'high'
}

/** 1 dp, or "no data" for null. */
export function formatScore(score: number | null): string {
  return score === null ? 'no data' : score.toFixed(1)
}

export interface StatRow {
  attribute_key: string
  name: string
  now: number | null
  compared: number | null
  confidence: number
  basis: string
}

/**
 * One row per current axis. The compared value comes from the snapshot (null when the attribute
 * is missing there or had no data); snapshot attributes that no longer exist are dropped.
 */
export function mergeRows(
  axes: readonly SkillRadarAxis[],
  snapshotValues: readonly SnapshotValueOut[] | null,
): StatRow[] {
  const byKey = new Map((snapshotValues ?? []).map((v) => [v.attribute_key, v]))
  return axes.map((a) => ({
    attribute_key: a.attribute_key,
    name: a.name,
    now: a.score,
    compared: byKey.get(a.attribute_key)?.score ?? null,
    confidence: a.confidence,
    basis: a.basis,
  }))
}

/** Top / bottom 2 among scored axes, disjoint (strengths win the middle when ≤ 4 scored). */
export function rankFallback(axes: readonly SkillRadarAxis[]): {
  strengths: string[]
  weaknesses: string[]
} {
  const scored = axes
    .filter((a): a is SkillRadarAxis & { score: number } => a.score !== null)
    .map((a, i) => ({ key: a.attribute_key, score: a.score, i }))
  const desc = [...scored].sort((a, b) => b.score - a.score || a.i - b.i)
  const strengths = desc.slice(0, 2).map((s) => s.key)
  const rest = desc.slice(2)
  const weaknesses = rest
    .slice(-2)
    .reverse()
    .map((s) => s.key)
  return { strengths, weaknesses }
}

/** Attribute key from a name: lowercase, non [a-z0-9] runs → "_", trimmed of "_", max 40. */
export function slugKey(name: string): string {
  return name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '')
    .slice(0, 40)
    .replace(/_+$/g, '')
}

export const KEY_PATTERN = /^[a-z0-9_]{1,40}$/

export type SourceDraft = StatSourceIn & { value_day?: string | null }

const blank = (s: string | null): string | null => {
  const t = s?.trim() ?? ''
  return t === '' ? null : t
}

/** Strip fields the source kind does not use, so the PUT carries no stale values. */
export function normalizeSource(s: SourceDraft): StatSourceIn {
  const base = { kind: s.kind, weight: s.weight, fallback: s.fallback }
  switch (s.kind) {
    case 'tutor_track':
      return {
        ...base,
        ref: blank(s.ref),
        topic_prefix: blank(s.topic_prefix),
        exclude_prefix: blank(s.exclude_prefix),
        window_days: null,
        value: null,
      }
    case 'track_practice':
      return {
        ...base,
        ref: blank(s.ref),
        topic_prefix: null,
        exclude_prefix: null,
        window_days: s.window_days,
        value: null,
      }
    case 'track_progress':
      return {
        ...base,
        ref: blank(s.ref),
        topic_prefix: null,
        exclude_prefix: null,
        window_days: null,
        value: null,
      }
    case 'self_rating':
      return {
        ...base,
        ref: null,
        topic_prefix: null,
        exclude_prefix: null,
        window_days: null,
        value: s.value,
      }
  }
}

/**
 * Recharts places a `null` radar value at the centre (radius 0) instead of skipping the vertex, so
 * a no-data axis is plotted as 0 with a hollow dot; the table and tooltip say "no data".
 */
export interface RadarDatum {
  key: string
  label: string
  basis: string
  confidence: number
  now: number
  nowMissing: boolean
  compared: number
  comparedMissing: boolean
}

export function toRadarData(rows: readonly StatRow[], hasCompared: boolean): RadarDatum[] {
  return rows.map((r) => ({
    key: r.attribute_key,
    label: r.now === null ? `${r.name} (no data)` : r.name,
    basis: r.basis,
    confidence: r.confidence,
    now: r.now ?? 0,
    nowMissing: r.now === null,
    compared: r.compared ?? 0,
    comparedMissing: hasCompared && r.compared === null,
  }))
}

/** `label ?? trigger · day_key`, the text shown in the compare select. */
export function snapshotLabel(s: Pick<SnapshotSummary, 'label' | 'trigger' | 'day_key'>): string {
  return s.label ?? `${s.trigger.replace('_', ' ')} · ${s.day_key}`
}

/** Header / legend text for the compared snapshot: always carries the day. */
export function compareTitle(s: Pick<SnapshotSummary, 'label' | 'trigger' | 'day_key'>): string {
  return s.label ? `${s.label} · ${s.day_key}` : snapshotLabel(s)
}

export interface HistoryChartPoint {
  idx: number
  /** Name stored in the snapshot (null for the live "now" point). */
  name: string | null
  day: string
  title: string
  score: number | null
  confidence: number
}

export function toHistoryPoints(h: StatHistory, nowDay: string | null): HistoryChartPoint[] {
  const pts: HistoryChartPoint[] = h.points.map((p, i) => ({
    idx: i,
    name: p.attribute_name,
    day: p.day_key,
    title: p.label ?? p.trigger.replace('_', ' '),
    score: p.score,
    confidence: p.confidence,
  }))
  if (h.current) {
    pts.push({
      idx: pts.length,
      name: null,
      day: nowDay ?? 'now',
      title: 'now',
      score: h.current.score,
      confidence: h.current.confidence,
    })
  }
  return pts
}
