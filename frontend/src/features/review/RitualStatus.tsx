import { Link } from 'react-router-dom'
import { useDayReview } from './api'
import { formatTimeOfDay } from './ritual'

/**
 * Two status pills for the Today page: "Morning plan ✓ 08:12" / "not done →" (links to
 * /review#morning) and the same for the shutdown (/review#shutdown).
 */
export function RitualStatus({ compact = false }: { compact?: boolean }) {
  const day = useDayReview()
  const state: PillState = day.isError ? 'offline' : day.data ? 'ready' : 'loading'
  return (
    <div className={`flex flex-wrap items-center gap-2 ${compact ? 'text-[11px]' : 'text-xs'}`}>
      <Pill
        label={compact ? 'Morning' : 'Morning plan'}
        doneAt={day.data?.morning_done_at ?? null}
        to="/review#morning"
        state={state}
      />
      <Pill
        label="Shutdown"
        doneAt={day.data?.shutdown_at ?? null}
        to="/review#shutdown"
        state={state}
      />
    </div>
  )
}

type PillState = 'loading' | 'ready' | 'offline'

function Pill({
  label,
  doneAt,
  to,
  state,
}: {
  label: string
  doneAt: string | null
  to: string
  state: PillState
}) {
  const base = 'inline-flex items-center gap-1 rounded-full border px-2 py-0.5 whitespace-nowrap'
  if (doneAt) {
    return (
      <span className={`${base} border-ok/40 text-ok`}>
        {label} ✓ <span className="tabular-nums">{formatTimeOfDay(doneAt)}</span>
      </span>
    )
  }
  if (state !== 'ready') {
    return (
      <span className={`${base} border-border text-muted`}>
        {label} · {state === 'offline' ? 'offline' : '…'}
      </span>
    )
  }
  return (
    <Link to={to} className={`${base} border-border text-muted hover:border-accent hover:text-fg`}>
      {label} · not done →
    </Link>
  )
}
