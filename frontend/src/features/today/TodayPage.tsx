import { useQuery } from '@tanstack/react-query'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { api } from '@/lib/api'
import { useHotkey } from '@/lib/hotkeys'
import { formatDayKey, formatMinutes } from '@/lib/time'

interface Health {
  day_key: string
}
interface Habit {
  id: number
  name: string
}
interface Track {
  key: string
  name: string
  tier: number
  weekly_target_minutes: number
}

/** M0: the shell of the home screen. M1 fills in plan blocks, habit check-offs and the status strip. */
export function TodayPage() {
  const health = useQuery({ queryKey: ['health'], queryFn: () => api.get<Health>('/health') })
  const habits = useQuery({ queryKey: ['habits'], queryFn: () => api.get<Habit[]>('/habits') })
  const tracks = useQuery({ queryKey: ['tracks'], queryFn: () => api.get<Track[]>('/tracks') })
  useHotkey('s', () => undefined, 'Start next block (M1)', { group: 'Today' })

  const tier1Target = (tracks.data ?? [])
    .filter((t) => t.tier === 1)
    .reduce((sum, t) => sum + t.weekly_target_minutes, 0)

  return (
    <div className="space-y-4">
      <header className="flex items-end justify-between">
        <div>
          <h1 className="text-xl font-semibold">
            {health.data ? formatDayKey(health.data.day_key) : 'Today'}
          </h1>
          <p className="text-xs text-muted">Day rolls over at 04:00 · Europe/London</p>
        </div>
        <Button variant="primary" hotkey="s" disabled title="Planner arrives in M1">
          Start next block
        </Button>
      </header>

      <div className="grid grid-cols-4 gap-3 text-sm">
        <Stat label="Focus today" value="0m" sub="target 5h 00m" />
        <Stat label="Tier 1 today" value="0m" sub={`weekly target ${formatMinutes(tier1Target)}`} />
        <Stat label="Questions" value="0" sub="MVD: 3 prob + 1 LC" />
        <Stat label="Streaks" value="—" sub="no data yet" />
      </div>

      <div className="grid grid-cols-3 gap-4">
        <Card title="Plan" className="col-span-2">
          <p className="text-sm text-muted">No plan for today. The plan editor arrives in M1.</p>
        </Card>
        <Card title="Habits">
          {habits.isError ? (
            <p className="text-sm text-bad">Can't reach the server.</p>
          ) : (
            <ul className="space-y-1.5 text-sm">
              {(habits.data ?? []).map((h) => (
                <li key={h.id} className="flex items-center gap-2 text-muted">
                  <span className="inline-block h-3.5 w-3.5 rounded-sm border border-border" />
                  {h.name}
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  )
}

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="rounded-lg border border-border bg-panel px-3 py-2">
      <div className="text-[11px] uppercase tracking-wider text-muted">{label}</div>
      <div className="text-lg font-semibold">{value}</div>
      {sub ? <div className="text-xs text-muted">{sub}</div> : null}
    </div>
  )
}
