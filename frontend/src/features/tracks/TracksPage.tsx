import { trackByKey, useItems, useTrackProgress, useTracks, useWeekSessionMinutes } from './api'
import { useHealth } from '@/features/settings'
import { CurriculaSection } from './CurriculaSection'
import { ProjectsSection } from './ProjectsSection'
import { sortItems } from './progress'
import { TI_KEY, TradingInterviewPanel } from './TradingInterviewPanel'
import { TracksTable } from './TracksTable'

/** Tracks: TradingInterview module tracker, priority tracks by tier, curricula per track. */
export function TracksPage() {
  const tracks = useTracks()
  const items = useItems()
  const progress = useTrackProgress()
  const health = useHealth()
  const weekSessions = useWeekSessionMinutes(health.data?.day_key)
  const sessionMinutes = new Map((weekSessions.data ?? []).map((m) => [m.track_key, m.minutes]))

  const all = tracks.data ?? []
  const allItems = items.data ?? []
  const prog = progress.data ?? []
  const ti = trackByKey(all, TI_KEY)
  const modules = sortItems(allItems.filter((i) => i.track_key === TI_KEY && i.kind === 'module'))
  const others = all.filter((t) => t.key !== TI_KEY)

  return (
    <div className="space-y-5">
      <header className="flex items-end justify-between">
        <div>
          <h1 className="text-xl font-semibold">Tracks</h1>
          <p className="text-xs text-muted">
            Priorities, weekly targets and curricula. "This week" in the table is focus-session
            time; the TradingInterview panel counts minutes logged on modules.
          </p>
        </div>
      </header>
      {tracks.isError || items.isError || progress.isError ? (
        <p className="text-sm text-bad">Can't reach the server.</p>
      ) : null}
      <TradingInterviewPanel
        track={ti}
        modules={modules}
        progress={prog.find((p) => p.track_key === TI_KEY)}
        loading={items.isPending}
      />
      <TracksTable tracks={all} sessionMinutes={sessionMinutes} />
      <CurriculaSection tracks={others} items={allItems} progress={prog} />
      <ProjectsSection tracks={all} />
    </div>
  )
}
