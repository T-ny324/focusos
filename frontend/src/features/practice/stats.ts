/** Pure helpers for the practice page: day/week keys, trend pivoting, parsing and formatting. */
import { KINDS } from './labels'
import type { AccuracyTrendPoint, QuestionKind } from './types'

// --- day and week keys (local dates; the server is the source of truth for "today") -------

export function parseDayKey(dayKey: string): Date {
  const [y, m, d] = dayKey.split('-').map(Number)
  return new Date(y, m - 1, d)
}

export function toDayKey(date: Date): string {
  const y = date.getFullYear()
  const m = String(date.getMonth() + 1).padStart(2, '0')
  const d = String(date.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

/** "2026-10-26" + (-1) → "2026-10-25". */
export function shiftDayKey(dayKey: string, days: number): string {
  const d = parseDayKey(dayKey)
  d.setDate(d.getDate() + days)
  return toDayKey(d)
}

/** ISO week key "YYYY-Www" for a local date (mirrors backend clock.week_key_for). */
export function isoWeekKey(date: Date): string {
  const d = new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()))
  const dow = d.getUTCDay() || 7 // Mon=1 … Sun=7
  d.setUTCDate(d.getUTCDate() + 4 - dow) // the Thursday decides the ISO year
  const yearStart = Date.UTC(d.getUTCFullYear(), 0, 1)
  const week = Math.ceil(((d.getTime() - yearStart) / 86_400_000 + 1) / 7)
  return `${d.getUTCFullYear()}-W${String(week).padStart(2, '0')}`
}

export function weekKeyFor(dayKey: string): string {
  return isoWeekKey(parseDayKey(dayKey))
}

/** The last `weeks` ISO week keys ending with the week of `endDayKey`, oldest first. */
export function lastWeekKeys(weeks: number, endDayKey: string): string[] {
  const out: string[] = []
  for (let i = weeks - 1; i >= 0; i--) {
    out.push(weekKeyFor(shiftDayKey(endDayKey, -7 * i)))
  }
  return out
}

// --- trend pivot ------------------------------------------------------------------------

/** One chart row per week: accuracy as a percentage per kind (null = no attempts that week). */
export interface TrendRow {
  week_key: string
  /** Short axis label, e.g. "W44". */
  label: string
  probability: number | null
  brainteaser: number | null
  leetcode: number | null
  attempts: Record<QuestionKind, number>
}

export function weekLabel(weekKey: string): string {
  const idx = weekKey.indexOf('-W')
  return idx === -1 ? weekKey : weekKey.slice(idx + 1)
}

/** Pivot (week, kind) points into one row per week in `weekKeys`, filling gaps with null. */
export function pivotTrend(points: readonly AccuracyTrendPoint[], weekKeys: string[]): TrendRow[] {
  const rows = new Map<string, TrendRow>()
  for (const week of weekKeys) {
    rows.set(week, {
      week_key: week,
      label: weekLabel(week),
      probability: null,
      brainteaser: null,
      leetcode: null,
      attempts: { probability: 0, brainteaser: 0, leetcode: 0 },
    })
  }
  for (const p of points) {
    const row = rows.get(p.week_key)
    if (!row) continue
    row[p.kind] = Math.round(p.accuracy * 1000) / 10
    row.attempts[p.kind] = p.attempts
  }
  return weekKeys.map((w) => rows.get(w)!)
}

/** Kinds that have at least one attempt in the rows (drives which lines/legend entries show). */
export function kindsWithData(rows: readonly TrendRow[]): QuestionKind[] {
  return KINDS.filter((k) => rows.some((r) => r.attempts[k] > 0))
}

// --- parsing and formatting -------------------------------------------------------------

/** "4.5" → 4.5; "3:12" → 3.2; "" → null; anything else → null. Never negative. */
export function parseMinutes(text: string): number | null {
  const s = text.trim()
  if (!s) return null
  const clock = /^(\d+):([0-5]?\d)$/.exec(s)
  if (clock) {
    const [, m, sec] = clock
    return Math.round((Number(m) + Number(sec) / 60) * 10) / 10
  }
  if (!/^\d+(\.\d+)?$/.test(s)) return null
  return Number(s)
}

/** Stopwatch seconds → minutes to one decimal (min 0.1); null when it never ran. */
export function stopwatchMinutes(seconds: number): number | null {
  if (seconds <= 0) return null
  return Math.max(0.1, Math.round(seconds / 6) / 10)
}

/** 0.6667 → "67%". */
export function formatPct(accuracy: number): string {
  return `${Math.round(accuracy * 100)}%`
}

/** 4.5 → "4.5m"; 12 → "12m"; null → "—". */
export function formatMins(minutes: number | null): string {
  if (minutes === null) return '—'
  const rounded = Math.round(minutes * 10) / 10
  return `${Number.isInteger(rounded) ? rounded : rounded.toFixed(1)}m`
}

/** ISO datetime → local "HH:MM". */
export function formatTimeOfDay(iso: string): string {
  const d = new Date(iso)
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

/** Text class for an accuracy: < 50% bad, < 80% warn, else ok. */
export function accuracyClass(accuracy: number): string {
  if (accuracy < 0.5) return 'text-bad'
  if (accuracy < 0.8) return 'text-warn'
  return 'text-ok'
}
