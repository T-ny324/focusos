import { useTopicStats } from './api'
import { KIND_SHORT, TOPIC_WINDOW_WEEKS } from './labels'
import { accuracyClass, formatMins, formatPct, shiftDayKey } from './stats'

const MAX_ROWS = 20

/** Per-(topic, kind) accuracy over the last 8 weeks, weakest first (as the server sorts it). */
export function WeakTopics({ dayKey }: { dayKey: string }) {
  const start = shiftDayKey(dayKey, -(TOPIC_WINDOW_WEEKS * 7 - 1))
  const stats = useTopicStats(start, '')

  if (stats.isError) return <p className="text-sm text-bad">Can't load topic stats.</p>
  const rows = (stats.data ?? []).slice(0, MAX_ROWS)
  if (stats.isSuccess && rows.length === 0) {
    return (
      <p className="text-sm text-muted">
        No tagged questions since {start}. Add topics when logging to see weak spots here.
      </p>
    )
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-[11px] uppercase tracking-wider text-muted">
            <th className="pr-2 pb-1.5 font-medium">Topic</th>
            <th className="pr-2 pb-1.5 font-medium">Kind</th>
            <th className="pr-2 pb-1.5 text-right font-medium">Accuracy</th>
            <th className="pr-2 pb-1.5 text-right font-medium">Solved</th>
            <th className="pr-2 pb-1.5 text-right font-medium">Avg min</th>
            <th className="pb-1.5 text-right font-medium">Last</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={`${r.kind}:${r.topic}`} className="border-t border-border">
              <td className="py-1 pr-2">{r.topic}</td>
              <td className="py-1 pr-2 text-xs text-muted">{KIND_SHORT[r.kind]}</td>
              <td className={`py-1 pr-2 text-right font-mono ${accuracyClass(r.accuracy)}`}>
                {formatPct(r.accuracy)}
              </td>
              <td className="py-1 pr-2 text-right font-mono text-muted">
                {r.solved}/{r.attempts}
              </td>
              <td className="py-1 pr-2 text-right font-mono text-muted">
                {formatMins(r.avg_minutes)}
              </td>
              <td className="py-1 text-right font-mono text-xs text-muted">
                {r.last_attempt_day ?? '—'}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
