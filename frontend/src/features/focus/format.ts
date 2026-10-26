/** Small presentational helpers shared by the focus views (components live in badges.tsx). */
import type { Track } from '@/features/tracks'
import type { SessionOutcome } from './types'

export type Tier = Track['tier']

// Full class names so Tailwind's scanner sees them.
const TIER_TEXT: Record<Tier, string> = { 1: 'text-tier1', 2: 'text-tier2', 3: 'text-tier3' }
const TIER_BG: Record<Tier, string> = { 1: 'bg-tier1', 2: 'bg-tier2', 3: 'bg-tier3' }

export function tierText(tier: Tier | undefined): string {
  return tier === undefined ? 'text-fg' : TIER_TEXT[tier]
}

export function tierBg(tier: Tier | undefined): string {
  return tier === undefined ? 'bg-muted' : TIER_BG[tier]
}

/** Local wall-clock "14:05" (or "14:05:09") for an ISO timestamp or epoch ms. */
export function clockTime(value: string | number, withSeconds = false): string {
  return new Date(value).toLocaleTimeString('en-GB', {
    hour: '2-digit',
    minute: '2-digit',
    ...(withSeconds ? { second: '2-digit' } : {}),
  })
}

export const OUTCOME_LABEL: Record<SessionOutcome, string> = {
  done: 'done',
  partial: 'partial',
  abandoned: 'abandoned',
}
