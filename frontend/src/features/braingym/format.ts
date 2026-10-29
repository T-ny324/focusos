import type { CubePenalty } from './types'

/** WCA-style: truncate (not round) to centiseconds. 12340 → "12.34", 62340 → "1:02.34". */
export function formatMs(ms: number): string {
  const cs = Math.floor(Math.max(0, ms) / 10)
  const totalSeconds = Math.floor(cs / 100)
  const hundredths = String(cs % 100).padStart(2, '0')
  const minutes = Math.floor(totalSeconds / 60)
  const seconds = totalSeconds % 60
  if (minutes === 0) return `${seconds}.${hundredths}`
  return `${minutes}:${String(seconds).padStart(2, '0')}.${hundredths}`
}

/** A stat that may be missing: "—" when null. */
export function formatStat(ms: number | null): string {
  return ms === null ? '—' : formatMs(ms)
}

/** A solve with its penalty: "12.34", "14.34+" (+2 applied), "DNF (12.34)". */
export function formatSolve(timeMs: number, penalty: CubePenalty): string {
  if (penalty === 'dnf') return `DNF (${formatMs(timeMs)})`
  if (penalty === '+2') return `${formatMs(timeMs + 2000)}+`
  return formatMs(timeMs)
}

export function penaltyLabel(penalty: CubePenalty): string {
  return penalty === 'dnf' ? 'DNF' : penalty === '+2' ? '+2' : ''
}

/** "mean 14.21 · 37 solves, 2 DNF" (DNF part only when known and non-zero). */
export function meanSummary(
  meanMs: number | null,
  count: number | undefined,
  dnf: number | undefined,
): string {
  const parts = [`mean ${formatStat(meanMs)}`]
  if (count !== undefined) {
    parts.push(`${count} solve${count === 1 ? '' : 's'}${dnf ? `, ${dnf} DNF` : ''}`)
  }
  return parts.join(' · ')
}
