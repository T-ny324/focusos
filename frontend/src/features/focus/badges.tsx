import { tierBg, type Tier } from './format'
import type { SessionState } from './types'

const STATE_CLASS: Record<SessionState, string> = {
  running: 'text-ok',
  paused: 'text-warn',
  finished: 'text-muted',
}

export function StateBadge({ state }: { state: SessionState }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider ${STATE_CLASS[state]}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden />
      {state}
    </span>
  )
}

export function TierDot({ tier }: { tier: Tier | undefined }) {
  return (
    <span className={`inline-block h-2 w-2 shrink-0 rounded-full ${tierBg(tier)}`} aria-hidden />
  )
}
