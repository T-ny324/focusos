import { Card } from '@/components/ui'
import { usePipelineSummary } from './api'

/** Compact "next actions" card (max 5) for the Today page. */
export function NextActionsCard() {
  const { data, isLoading, isError } = usePipelineSummary()
  const items = data?.next_actions.slice(0, 5) ?? []
  const dueSoon = data?.due_soon.length ?? 0
  return (
    <Card
      title="Applications"
      action={
        dueSoon > 0 ? <span className="text-xs text-warn">{dueSoon} due soon</span> : undefined
      }
    >
      {isLoading ? (
        <p className="text-sm text-muted">Loading…</p>
      ) : isError ? (
        <p className="text-sm text-bad">Could not load applications.</p>
      ) : items.length === 0 ? (
        <p className="text-sm text-muted">No next actions.</p>
      ) : (
        <ul className="space-y-1 text-sm">
          {items.map((a) => (
            <li key={a.id} className="truncate">
              <span className="text-muted">{a.company}</span> · {a.next_action}
            </li>
          ))}
        </ul>
      )}
      {data ? (
        <p className="mt-2 text-xs text-muted">
          Sent today {data.applied_today} · this week {data.applied_this_week}
        </p>
      ) : null}
    </Card>
  )
}
