import { Card } from '@/components/ui'
import { trackByKey, useTracks } from '@/features/tracks'
import { formatDayKey, formatMinutes } from '@/lib/time'
import { useTodaySummary } from './api'
import { TierDot } from './badges'

/** Finished sessions of the day against the daily target. Real numbers, no cheer. */
export function TodaySummaryCard() {
  const summary = useTodaySummary()
  const tracks = useTracks()
  const s = summary.data

  if (summary.isError) {
    return (
      <Card title="Today">
        <p className="text-sm text-bad">Can't reach the server.</p>
      </Card>
    )
  }
  if (!s) {
    return (
      <Card title="Today">
        <p className="text-sm text-muted">…</p>
      </Card>
    )
  }

  const pct = s.target_minutes > 0 ? Math.round((s.focus_minutes / s.target_minutes) * 100) : 0
  const rating = s.avg_focus_rating === null ? '—' : `${s.avg_focus_rating.toFixed(1)}/5`

  return (
    <Card
      title="Today"
      action={<span className="text-xs text-muted">{formatDayKey(s.day_key)}</span>}
    >
      <div className="text-[11px] uppercase tracking-wider text-muted">Focus</div>
      <div className="flex items-baseline gap-2">
        <span className="text-2xl font-semibold">{formatMinutes(s.focus_minutes)}</span>
        <span className="text-xs text-muted">
          of {formatMinutes(s.target_minutes)} · {pct}%
        </span>
      </div>
      <div
        className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-accent/20"
        role="meter"
        aria-valuemin={0}
        aria-valuemax={s.target_minutes}
        aria-valuenow={s.focus_minutes}
        aria-label="Focus minutes against today's target"
      >
        <div
          className="h-full rounded-full bg-accent"
          style={{ width: `${Math.min(100, pct)}%` }}
        />
      </div>

      <dl className="mt-4 grid grid-cols-3 gap-2 text-sm md:grid-cols-1 lg:grid-cols-3">
        <Stat label="Sessions" value={String(s.sessions)} />
        <Stat label="Distractions" value={String(s.distractions)} />
        <Stat label="Avg focus" value={rating} />
      </dl>

      {s.by_track.length > 0 ? (
        <ul className="mt-4 space-y-1 border-t border-border pt-3 text-sm">
          {s.by_track.map((row) => {
            const track = trackByKey(tracks.data, row.track_key)
            return (
              <li key={row.track_key} className="flex items-center gap-2">
                <TierDot tier={track?.tier} />
                <span className="min-w-0 flex-1 truncate">{track?.name ?? row.track_key}</span>
                <span className="tabular-nums">{formatMinutes(row.minutes)}</span>
                <span className="w-14 text-right text-xs text-muted">
                  {row.sessions} {row.sessions === 1 ? 'session' : 'sessions'}
                </span>
              </li>
            )
          })}
        </ul>
      ) : (
        <p className="mt-4 border-t border-border pt-3 text-xs text-muted">
          No finished sessions yet today.
        </p>
      )}
    </Card>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-[11px] uppercase tracking-wider text-muted">{label}</dt>
      <dd className="text-base font-semibold tabular-nums">{value}</dd>
    </div>
  )
}
