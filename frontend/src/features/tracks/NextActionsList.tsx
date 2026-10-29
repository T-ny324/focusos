import { useProjects } from './api'
import { nextActions } from './projects'
import { TrackBadge } from './TrackBadge'

/** Active projects' next actions (max 5, most recently touched first) — for the Today page. */
export function NextActionsList({ max = 5 }: { max?: number }) {
  const projects = useProjects()
  const items = nextActions(projects.data ?? [], max)
  if (items.length === 0) {
    return (
      <p className="text-xs text-muted">
        {projects.isPending ? 'Loading…' : 'No next actions set on active projects.'}
      </p>
    )
  }
  return (
    <ul className="space-y-1">
      {items.map((p) => (
        <li key={p.id} className="flex items-baseline gap-2 text-sm">
          <TrackBadge trackKey={p.track_key} className="w-36 shrink-0" />
          <span className="min-w-0 flex-1 truncate" title={p.next_action ?? ''}>
            {p.next_action}
          </span>
          <span className="shrink-0 text-xs text-muted">{p.name}</span>
        </li>
      ))}
    </ul>
  )
}
