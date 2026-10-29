import { dayKeyFor } from '@/lib/time'
import { groupByTier, parseTargetInput } from './progress'
import type { ProjectOut, ProjectStatus, Track } from './types'

export const PROJECT_STATUS_ORDER: Record<ProjectStatus, number> = { active: 0, paused: 1, done: 2 }

/** Active, paused, done; then most recently updated first (matches the backend listing). */
export function sortProjects<T extends Pick<ProjectOut, 'status' | 'updated_at'>>(
  projects: readonly T[],
): T[] {
  return [...projects].sort(
    (a, b) =>
      PROJECT_STATUS_ORDER[a.status] - PROJECT_STATUS_ORDER[b.status] ||
      Date.parse(b.updated_at) - Date.parse(a.updated_at),
  )
}

function dayNumber(key: string): number | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(key)
  return m ? Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])) / 86_400_000 : null
}

/** ISO timestamp → "today" | "yesterday" | "3 d ago" | "—" (null/invalid). `todayKey` is the app day. */
export function relativeDay(iso: string | null | undefined, todayKey: string): string {
  if (!iso) return '—'
  const t = Date.parse(iso)
  const today = dayNumber(todayKey)
  const then = Number.isNaN(t) ? null : dayNumber(dayKeyFor(new Date(t)))
  if (today === null || then === null) return '—'
  const diff = today - then
  if (diff <= 0) return 'today'
  if (diff === 1) return 'yesterday'
  return `${diff} d ago`
}

/**
 * Minutes field → integer minutes. Empty = 0 (minutes are optional). Accepts "45", "45m", "1h",
 * "1h30", "1:30", "1.5h". Returns null when unreadable.
 */
export const MAX_LOG_MINUTES = 1440

export function parseMinutesInput(text: string): number | null {
  if (text.trim() === '') return 0
  const n = parseTargetInput(text)
  return n !== null && n > MAX_LOG_MINUTES ? null : n
}

/** Active projects with a next action, most recently touched first, capped at `max`. */
export function nextActions(projects: readonly ProjectOut[], max = 5): ProjectOut[] {
  return sortProjects(
    projects.filter((p) => p.status === 'active' && (p.next_action ?? '').trim() !== ''),
  ).slice(0, max)
}

/** First Tier 2 track, else the first active track in tier order. */
export function defaultProjectTrack(tracks: Track[]): string {
  const active = tracks.filter((t) => t.active)
  const tier2 = active.filter((t) => t.tier === 2)
  return groupByTier(tier2.length > 0 ? tier2 : active)[0]?.tracks[0]?.key ?? ''
}
