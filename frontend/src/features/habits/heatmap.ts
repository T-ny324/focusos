/** Pure layout helpers for the GitHub-style heatmap — unit-tested in heatmap.test.ts. */
import type { HeatmapCell } from './types'

/** Seven slots, Monday first; `null` where the range has no day (partial first/last week, gaps). */
export type HeatmapColumn = (HeatmapCell | null)[]

export interface MonthLabel {
  column: number
  label: string
}

export const WEEKDAY_LABELS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'] as const
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const MS_PER_DAY = 86_400_000

function utcMs(dayKey: string): number {
  const [y, m, d] = dayKey.split('-').map(Number)
  return Date.UTC(y, m - 1, d)
}

/** 0 = Monday … 6 = Sunday (timezone-independent). */
export function weekdayIndex(dayKey: string): number {
  return (new Date(utcMs(dayKey)).getUTCDay() + 6) % 7
}

/** Whole days from `a` to `b` (negative when b is earlier). */
export function daysBetween(a: string, b: string): number {
  return Math.round((utcMs(b) - utcMs(a)) / MS_PER_DAY)
}

function compareDayKeys(a: HeatmapCell, b: HeatmapCell): number {
  return a.day_key < b.day_key ? -1 : a.day_key > b.day_key ? 1 : 0
}

/**
 * Lay cells out one column per ISO week (Mon → Sun, top to bottom), oldest week first.
 * The first week is padded with leading nulls when the range starts mid-week and the last week
 * with trailing nulls when it ends mid-week; days missing from the input stay null.
 */
export function heatmapGrid(cells: HeatmapCell[]): HeatmapColumn[] {
  if (cells.length === 0) return []
  const sorted = [...cells].sort(compareDayKeys)
  const first = sorted[0].day_key
  const last = sorted[sorted.length - 1].day_key
  const lead = weekdayIndex(first)
  const slots = lead + daysBetween(first, last) + 1
  const columns: HeatmapColumn[] = Array.from({ length: Math.ceil(slots / 7) }, () =>
    Array<HeatmapCell | null>(7).fill(null),
  )
  for (const cell of sorted) {
    const idx = lead + daysBetween(first, cell.day_key)
    columns[Math.floor(idx / 7)][idx % 7] = cell
  }
  return columns
}

function firstCell(column: HeatmapColumn | undefined): HeatmapCell | null {
  return column?.find((c) => c !== null) ?? null
}

function monthOf(dayKey: string): number {
  return Number(dayKey.slice(5, 7)) - 1
}

/**
 * Month labels for the header row: one at every column whose first day falls in a different month
 * from the previous column's. Column 0 is labelled too unless the next label is fewer than three
 * columns away (the two would overlap).
 */
export function monthLabels(columns: HeatmapColumn[]): MonthLabel[] {
  const labels: MonthLabel[] = []
  let previous: number | null = null
  columns.forEach((column, i) => {
    const cell = firstCell(column)
    if (!cell) return
    const month = monthOf(cell.day_key)
    if (previous !== null && month !== previous) labels.push({ column: i, label: MONTHS[month] })
    previous = month
  })
  const start = firstCell(columns[0])
  if (start && (labels.length === 0 || labels[0].column >= 3)) {
    labels.unshift({ column: 0, label: MONTHS[monthOf(start.day_key)] })
  }
  return labels
}

/** 0.8333 → "83%". */
export function formatRate(rate: number): string {
  return `${Math.round(rate * 100)}%`
}
