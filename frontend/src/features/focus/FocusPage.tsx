import { useCurrentSession } from './api'
import { RunningSession } from './RunningSession'
import { SessionsTodayCard } from './SessionsTodayCard'
import { StartSessionDialog } from './StartSessionDialog'
import { TodaySummaryCard } from './TodaySummaryCard'

/** /focus: the open session when there is one, otherwise a calm place to start the next. */
export function FocusPage() {
  const current = useCurrentSession()

  if (current.isError) {
    return <p className="text-sm text-bad">Can't reach the server.</p>
  }
  if (current.isPending) {
    return <p className="text-sm text-muted">…</p>
  }
  if (current.data) {
    return <RunningSession session={current.data} />
  }
  return (
    <div className="space-y-4">
      <header>
        <h1 className="text-xl font-semibold">Focus</h1>
        <p className="text-xs text-muted">
          One session at a time. Pick the track, say exactly what you will finish
          <span className="pointer-coarse:hidden">, press Enter</span>.
        </p>
      </header>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div className="md:col-span-2">
          <StartSessionDialog inline />
        </div>
        <TodaySummaryCard />
      </div>
      <SessionsTodayCard />
    </div>
  )
}
