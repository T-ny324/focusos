import type { TopicOut, TrackOut, TrackProgressOut } from './types'

export const TARGET_LEVELS = [1, 2, 3, 4] as const

/** "63 %" for a percentage, "no data" when null (never 0). */
export function formatPct(n: number | null | undefined): string {
  if (n === null || n === undefined || !Number.isFinite(n)) return 'no data'
  return `${Math.round(n)} %`
}

/** Bar width 0–100 for a percentage; null renders as an empty bar. */
export function barWidth(n: number | null | undefined): number {
  if (n === null || n === undefined || !Number.isFinite(n)) return 0
  return Math.max(0, Math.min(100, n))
}

/** Split into active tracks (sort order, then name) and archived tracks (same order). */
export function splitByStatus<T extends { status: string; sort_order: number; name: string }>(
  tracks: readonly T[],
): { active: T[]; archived: T[] } {
  const sorted = [...tracks].sort(
    (a, b) => a.sort_order - b.sort_order || a.name.localeCompare(b.name),
  )
  return {
    active: sorted.filter((t) => t.status === 'active'),
    archived: sorted.filter((t) => t.status !== 'active'),
  }
}

/** Topics keyed by track slug, ordered by sort_order then name; active topics first. */
export function groupTopicsByTrack(topics: readonly TopicOut[]): Map<string, TopicOut[]> {
  const out = new Map<string, TopicOut[]>()
  for (const t of topics) {
    const list = out.get(t.track)
    if (list) list.push(t)
    else out.set(t.track, [t])
  }
  for (const list of out.values()) {
    list.sort(
      (a, b) =>
        Number(a.archived) - Number(b.archived) ||
        a.sort_order - b.sort_order ||
        a.name.localeCompare(b.name),
    )
  }
  return out
}

export interface OrderUpdate {
  slug: string
  sort_order: number
}

/**
 * Swap the sort orders of tracks[index] and its neighbour (direction -1 = up, 1 = down).
 * `tracks` must already be in display order. Returns [] at the ends. If the two share a
 * sort_order, the moved track is nudged by one so the swap still changes the order.
 */
export function swapOrder(
  tracks: readonly Pick<TrackOut, 'slug' | 'sort_order'>[],
  index: number,
  direction: -1 | 1,
): OrderUpdate[] {
  const a = tracks[index]
  const b = tracks[index + direction]
  if (!a || !b) return []
  if (a.sort_order === b.sort_order) {
    return [{ slug: a.slug, sort_order: a.sort_order + direction }]
  }
  return [
    { slug: a.slug, sort_order: b.sort_order },
    { slug: b.slug, sort_order: a.sort_order },
  ]
}

export type WeightResult = { ok: true; value: number } | { ok: false; error: string }

/** Parse a weight text field: finite number > 0. */
export function parseWeight(text: string): WeightResult {
  const n = Number(text.trim())
  if (text.trim() === '' || !Number.isFinite(n) || n <= 0) {
    return { ok: false, error: 'Weight must be a number above 0.' }
  }
  return { ok: true, value: n }
}

/** "3/5 topics seen · mean level 1.4 · weight 2 · target L3" */
export function trackSummary(t: TrackProgressOut): string {
  const mean = t.mean_level === null ? '–' : t.mean_level.toFixed(1)
  return `${t.topics_seen}/${t.topics} topics seen · mean level ${mean} · weight ${t.weight} · target L${t.target_level}`
}
