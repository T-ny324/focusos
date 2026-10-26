/** Pure helpers for the tracks feature (no React, no DOM). Unit-tested in progress.test.ts. */
import type { PresetKind, Tier, Track } from './types'

export const TIER_LABELS: Record<Tier, string> = {
  1: 'Job-search grind',
  2: 'Deep skills',
  3: 'Brain gym',
}

export const PRESET_OPTIONS: ReadonlyArray<{ value: PresetKind; label: string }> = [
  { value: 'pomodoro', label: 'Pomodoro' },
  { value: 'deepwork', label: 'Deep work' },
  { value: 'free', label: 'Free' },
]

export function isPresetKind(value: string): value is PresetKind {
  return PRESET_OPTIONS.some((o) => o.value === value)
}

/** Round and clamp to 0–100 (NaN/Infinity → 0). For inputs, not for displayed numbers. */
export function clampPct(value: number): number {
  if (!Number.isFinite(value)) return 0
  return Math.min(100, Math.max(0, Math.round(value)))
}

/** done/total as a whole-number percentage. 0 when total ≤ 0; not clamped (120% stays honest). */
export function pctOf(done: number, total: number): number {
  if (total <= 0 || !Number.isFinite(done) || !Number.isFinite(total)) return 0
  return Math.round((done / total) * 100)
}

/** 130 → "2h 10m", 600 → "10h", 45 → "45m", 0 → "0m". No zero padding (lib/time's is for clocks). */
export function formatMinutesCompact(minutes: number): string {
  const m = Math.max(0, Math.round(Number.isFinite(minutes) ? minutes : 0))
  const h = Math.floor(m / 60)
  const rest = m % 60
  if (h === 0) return `${rest}m`
  if (rest === 0) return `${h}h`
  return `${h}h ${rest}m`
}

/** "2h 10m / 10h (22%)"; with no target: "2h 10m / no target". */
export function formatMinutesVsTarget(minutes: number, target: number): string {
  const done = formatMinutesCompact(minutes)
  if (!(target > 0)) return `${done} / no target`
  return `${done} / ${formatMinutesCompact(target)} (${pctOf(minutes, target)}%)`
}

/**
 * Weekly-target input → minutes. Accepts "10:30", "10h 30m", "10h30", "10h", "2.5h", "630", "630m".
 * Returns null when it can't be read (callers keep the old value).
 */
export function parseTargetInput(text: string): number | null {
  const s = text.trim().toLowerCase().replace(/\s+/g, '')
  if (s === '') return null
  const hhmm = /^(\d+):([0-5]?\d)$/.exec(s)
  if (hhmm) return Number(hhmm[1]) * 60 + Number(hhmm[2])
  const hm = /^(\d+(?:\.\d+)?)h(?:(\d+)m?)?$/.exec(s)
  if (hm) return Math.round(Number(hm[1]) * 60 + Number(hm[2] ?? 0))
  const mins = /^(\d+)m?$/.exec(s)
  if (mins) return Number(mins[1])
  return null
}

/** 630 → "10:30", 0 → "0:00". The h:mm form parseTargetInput reads back. */
export function formatTargetInput(minutes: number): string {
  const m = Math.max(0, Math.round(Number.isFinite(minutes) ? minutes : 0))
  return `${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}`
}

/** Tailwind text colour for a tier (tokens in index.css). Unknown tiers read as muted. */
export function tierColorClass(tier: number): string {
  switch (tier) {
    case 1:
      return 'text-tier1'
    case 2:
      return 'text-tier2'
    case 3:
      return 'text-tier3'
    default:
      return 'text-muted'
  }
}

/** Background variant of tierColorClass, for the colour dot when a track has no `color`. */
export function tierDotClass(tier: number): string {
  switch (tier) {
    case 1:
      return 'bg-tier1'
    case 2:
      return 'bg-tier2'
    case 3:
      return 'bg-tier3'
    default:
      return 'bg-muted'
  }
}

/** Last non-blank line of an item's notes (set_progress appends "[YYYY-MM-DD] text" lines). */
export function lastNotesLine(notes: string | null | undefined): string | null {
  if (!notes) return null
  const lines = notes
    .split('\n')
    .map((l) => l.trim())
    .filter((l) => l.length > 0)
  return lines.length ? lines[lines.length - 1] : null
}

/** Tracks grouped by tier 1→3, each group in seeded order (sort_order, then key). Empty tiers omitted. */
export function groupByTier(tracks: Track[]): Array<{ tier: Tier; tracks: Track[] }> {
  const sorted = [...tracks].sort(
    (a, b) => a.tier - b.tier || a.sort_order - b.sort_order || a.key.localeCompare(b.key),
  )
  const groups: Array<{ tier: Tier; tracks: Track[] }> = []
  for (const t of sorted) {
    const last = groups[groups.length - 1]
    if (last && last.tier === t.tier) last.tracks.push(t)
    else groups.push({ tier: t.tier, tracks: [t] })
  }
  return groups
}

/** Items in the backend's listing order (order, then id). */
export function sortItems<T extends { order: number; id: number }>(items: T[]): T[] {
  return [...items].sort((a, b) => a.order - b.order || a.id - b.id)
}

/** Next free `order` for a new item: max + 1, or 0 for an empty list. */
export function nextOrder(items: ReadonlyArray<{ order: number }>): number {
  let max = -1
  for (const i of items) if (i.order > max) max = i.order
  return max + 1
}

/** Monday..Sunday day keys of the ISO week containing `dayKey` ("YYYY-MM-DD"). */
export function isoWeekBounds(dayKey: string): { start: string; end: string } {
  const [y, m, d] = dayKey.split('-').map(Number)
  const date = new Date(Date.UTC(y, m - 1, d))
  const dow = (date.getUTCDay() + 6) % 7 // Monday = 0
  const monday = new Date(date)
  monday.setUTCDate(date.getUTCDate() - dow)
  const sunday = new Date(monday)
  sunday.setUTCDate(monday.getUTCDate() + 6)
  const key = (x: Date) => x.toISOString().slice(0, 10)
  return { start: key(monday), end: key(sunday) }
}
