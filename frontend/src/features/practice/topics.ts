/**
 * Topic-tag normalisation, mirroring backend/modules/practice/topics.py so the chips the user
 * sees are exactly what the server stores.
 */

const SEPARATORS = /[\s_]+/g
const DISALLOWED = /[^a-z0-9-]/g
const REPEATED_HYPHENS = /-{2,}/g
const EDGE_HYPHENS = /^-+|-+$/g

/**
 * Lower-case, trim, spaces/underscores → hyphens, drop anything outside [a-z0-9-], collapse
 * repeated hyphens, trim hyphens at the ends. Returns "" when nothing survives.
 * Disallowed characters go *before* the collapse so "dp / graphs" → "dp-graphs".
 */
export function normaliseTopic(raw: string): string {
  return raw
    .trim()
    .toLowerCase()
    .replace(SEPARATORS, '-')
    .replace(DISALLOWED, '')
    .replace(REPEATED_HYPHENS, '-')
    .replace(EDGE_HYPHENS, '')
}

/** `normaliseTopic` each tag, drop empties, de-duplicate keeping the first occurrence. */
export function normaliseTopics(raw: readonly string[]): string[] {
  const seen = new Set<string>()
  const out: string[] = []
  for (const item of raw) {
    const topic = normaliseTopic(item)
    if (topic && !seen.has(topic)) {
      seen.add(topic)
      out.push(topic)
    }
  }
  return out
}

/** Split free text on commas ("dp, graphs") into normalised unique tags. */
export function parseTopicInput(text: string): string[] {
  return normaliseTopics(text.split(','))
}

/**
 * Append the tags typed in `raw` (comma-separated) to `tags`, normalised and de-duplicated.
 * Returns the same array instance when nothing new was added, so callers can skip a re-render.
 */
export function addTopics(tags: readonly string[], raw: string): string[] {
  const merged = normaliseTopics([...tags, ...raw.split(',')])
  if (merged.length === tags.length && merged.every((t, i) => t === tags[i])) {
    return tags as string[]
  }
  return merged
}
