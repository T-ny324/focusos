import { Card } from '@/components/ui'
import { trackByKey, useTracks } from '@/features/tracks'
import { formatMinutes } from '@/lib/time'
import { useSessionsToday } from './api'
import { TierDot } from './badges'
import { OUTCOME_LABEL, clockTime } from './format'

/** Every session of the day, oldest first: the honest log behind the summary numbers. */
export function SessionsTodayCard() {
  const sessions = useSessionsToday()
  const tracks = useTracks()
  const rows = sessions.data ?? []

  return (
    <Card
      title="Sessions today"
      action={rows.length ? <span className="text-xs text-muted">{rows.length}</span> : null}
    >
      {sessions.isError ? (
        <p className="text-sm text-bad">Can't reach the server.</p>
      ) : rows.length === 0 ? (
        <p className="text-sm text-muted">
          {sessions.isPending ? '…' : 'Nothing logged yet. The first session is the hard one.'}
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[34rem] text-sm">
            <thead className="text-left text-[11px] uppercase tracking-wider text-muted">
              <tr>
                <th className="py-1 pr-3 font-medium">Start</th>
                <th className="py-1 pr-3 font-medium">Track</th>
                <th className="py-1 pr-3 font-medium">Intention</th>
                <th className="py-1 pr-3 text-right font-medium">Minutes</th>
                <th className="py-1 pr-3 text-right font-medium">Focus</th>
                <th className="py-1 font-medium">Outcome</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((s) => {
                const track = trackByKey(tracks.data, s.track_key)
                const finished = s.state === 'finished'
                return (
                  <tr key={s.id} className="border-t border-border">
                    <td className="py-1.5 pr-3 tabular-nums text-muted">
                      {clockTime(s.started_at)}
                    </td>
                    <td className="py-1.5 pr-3">
                      <span className="inline-flex items-center gap-2">
                        <TierDot tier={track?.tier} />
                        {track?.name ?? s.track_key}
                      </span>
                    </td>
                    <td className="max-w-xs truncate py-1.5 pr-3" title={s.intention}>
                      {s.intention}
                    </td>
                    <td className="py-1.5 pr-3 text-right tabular-nums">
                      {finished ? formatMinutes(s.actual_minutes ?? 0) : s.state}
                      {s.planned_minutes !== null ? (
                        <span className="text-muted"> / {formatMinutes(s.planned_minutes)}</span>
                      ) : null}
                    </td>
                    <td className="py-1.5 pr-3 text-right tabular-nums">
                      {s.focus_rating === null ? '—' : `${s.focus_rating}/5`}
                      {s.distractions.length ? (
                        <span className="text-muted"> · {s.distractions.length}d</span>
                      ) : null}
                    </td>
                    <td
                      className={`py-1.5 ${s.outcome === 'abandoned' ? 'text-bad' : s.outcome === 'partial' ? 'text-warn' : 'text-muted'}`}
                    >
                      {s.outcome === null ? '—' : OUTCOME_LABEL[s.outcome]}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}
