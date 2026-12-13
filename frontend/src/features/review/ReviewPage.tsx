import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'
import { Card } from '@/components/ui'
import { usePrefs } from '@/features/settings'
import { formatDayKey } from '@/lib/time'
import { useDayReview, useRecentReviews } from './api'
import { MorningPlanCard } from './MorningPlanCard'
import { ShutdownCard } from './ShutdownCard'
import { ratingDots, ratingLabel } from './ritual'
import type { DayReviewOut } from './types'

const RECENT_DAYS = 14
type Ritual = 'morning' | 'shutdown'

/**
 * Today's two rituals side by side, then the last two weeks. One card is `active` (owns the digit
 * and mod+enter hotkeys, gets the caret): `#morning` / `#shutdown` in the URL pick it explicitly,
 * otherwise it's the morning plan until that's done, then the shutdown.
 */
export function ReviewPage() {
  const { hash } = useLocation()
  const day = useDayReview()
  const prefs = usePrefs()
  const recent = useRecentReviews(RECENT_DAYS)

  const loaded = day.data !== undefined
  const morningDone = day.data?.morning_done_at != null
  const shutdownDone = day.data?.shutdown_at != null
  const active: Ritual =
    hash === '#morning' && !morningDone
      ? 'morning'
      : hash === '#shutdown' && !shutdownDone
        ? 'shutdown'
        : morningDone
          ? 'shutdown'
          : 'morning'

  useEffect(() => {
    if (!loaded || (hash !== '#morning' && hash !== '#shutdown')) return
    document.getElementById(hash.slice(1))?.scrollIntoView({ block: 'start' })
  }, [hash, loaded])

  return (
    <div className="space-y-4">
      <header>
        <h1 className="text-xl font-semibold">
          {day.data ? formatDayKey(day.data.day_key) : 'Review'}
        </h1>
        <p className="text-xs text-muted">
          Morning plan under 2 min · shutdown under 3 min
          {prefs.data ? ` · shutdown due ${prefs.data.shutdown_time}` : ''}
        </p>
      </header>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <section id="morning" className="scroll-mt-4">
          <MorningPlanCard active={active === 'morning'} autoFocus={active === 'morning'} />
        </section>
        <section id="shutdown" className="scroll-mt-4">
          <ShutdownCard active={active === 'shutdown'} autoFocus={active === 'shutdown'} />
        </section>
      </div>

      <Card
        title="Recent days"
        action={<span className="text-xs text-muted">last {RECENT_DAYS} days</span>}
      >
        <RecentDays rows={recent.data} error={recent.isError} today={day.data?.day_key} />
      </Card>
    </div>
  )
}

function RecentDays({
  rows,
  error,
  today,
}: {
  rows: DayReviewOut[] | undefined
  error: boolean
  today: string | undefined
}) {
  if (error) return <p className="text-sm text-bad">Can't reach the server.</p>
  if (!rows) return <p className="text-sm text-muted">…</p>
  if (rows.length === 0) return <p className="text-sm text-muted">No days recorded yet.</p>
  return (
    <ul className="divide-y divide-border text-sm">
      {rows.map((r) => (
        <li
          key={r.day_key}
          className="grid grid-cols-[1fr_auto] items-baseline gap-x-3 gap-y-0.5 py-1.5 sm:grid-cols-[7rem_8rem_1fr_auto]"
        >
          <span className="whitespace-nowrap">
            {formatDayKey(r.day_key)}
            {r.day_key === today ? <span className="text-muted"> · today</span> : null}
          </span>
          <span className="whitespace-nowrap">
            {r.rating !== null ? (
              <>
                <span className="font-mono">{ratingDots(r.rating)}</span>
                <span className="text-muted"> {ratingLabel(r.rating)}</span>
              </>
            ) : (
              <span className="text-muted">—</span>
            )}
          </span>
          <span className="col-span-2 truncate sm:col-span-1" title={r.lesson ?? undefined}>
            {r.lesson ?? <span className="text-muted">no lesson</span>}
          </span>
          <span className="col-span-2 flex gap-2 text-xs whitespace-nowrap tabular-nums sm:col-span-1">
            <Marker label="AM" done={r.morning_done_at !== null} />
            <Marker label="PM" done={r.shutdown_at !== null} />
          </span>
        </li>
      ))}
    </ul>
  )
}

function Marker({ label, done }: { label: string; done: boolean }) {
  return (
    <span
      className={done ? 'text-ok' : 'text-muted'}
      title={done ? `${label} done` : `${label} not done`}
    >
      {label} {done ? '✓' : '–'}
    </span>
  )
}
