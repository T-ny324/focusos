import { formatMinutes } from '@/lib/time'
import { useChess, useChessSummary, useDeleteChess } from './api'
import { ChessDialog } from './ChessDialog'
import type { ChessEntryOut } from './types'

function detail(e: ChessEntryOut): string {
  if (e.kind === 'game') {
    return [e.result, e.color, e.opening, e.time_control].filter(Boolean).join(' · ')
  }
  if (e.kind === 'puzzles') return `${e.puzzles_count ?? 0} puzzles`
  return [e.opening, e.notes].filter(Boolean).join(' · ')
}

export function ChessLog({
  logOpen,
  onLogOpenChange,
}: {
  logOpen: boolean
  onLogOpenChange: (open: boolean) => void
}) {
  const summary = useChessSummary()
  const entries = useChess(20)
  const del = useDeleteChess()
  const s = summary.data

  function remove(e: ChessEntryOut) {
    if (window.confirm(`Delete this ${e.kind} entry?`)) del.mutate(e.id)
  }

  return (
    <div className="space-y-3">
      <p className="font-mono text-sm tabular-nums text-muted">
        {s
          ? [
              `games ${s.wins}W/${s.losses}L/${s.draws}D`,
              `win rate ${s.win_rate === null ? '—' : `${Math.round(s.win_rate * 100)}%`}`,
              `puzzles ${s.puzzles_total}`,
              `rating ${s.latest_rating ?? '—'}`,
              formatMinutes(s.minutes_total),
            ].join(' · ')
          : '—'}
      </p>
      {entries.isSuccess && entries.data.length === 0 ? (
        <p className="text-sm text-muted">Nothing logged yet. Press c to log a game.</p>
      ) : (
        <table className="w-full text-sm">
          <tbody className="divide-y divide-border">
            {(entries.data ?? []).map((e) => (
              <tr key={e.id}>
                <td className="py-1 pr-2 text-xs text-muted tabular-nums">{e.day_key.slice(5)}</td>
                <td className="py-1 pr-2">{e.kind}</td>
                <td className="py-1 pr-2 text-muted">{detail(e)}</td>
                <td className="py-1 pr-2 text-right font-mono text-xs tabular-nums text-muted">
                  {e.rating ?? ''}
                </td>
                <td className="py-1 pr-2 text-right font-mono text-xs tabular-nums text-muted">
                  {e.minutes > 0 ? `${e.minutes}m` : ''}
                </td>
                <td className="py-1 text-right">
                  <button
                    type="button"
                    aria-label="Delete entry"
                    onClick={() => remove(e)}
                    className="px-1 text-muted hover:text-bad"
                  >
                    ×
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <ChessDialog open={logOpen} onClose={() => onLogOpenChange(false)} />
    </div>
  )
}
