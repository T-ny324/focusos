import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Button, useToast } from '@/components/ui'
import { useCurrentSession } from '@/features/focus'
import { ReviewDialog, useReviewSummary } from '@/features/practice'
import { TrackBadge, useTracks } from '@/features/tracks'
import { useStartBlock, usePlan } from './api'
import { hhmm, reviewDueLabel } from './plan'
import { SkipDialog } from './SkipDialog'
import { StatusPill } from './StatusPill'
import type { BlockOut } from './types'

function minutesLabel(b: BlockOut): string {
  if (b.actual_minutes !== null && b.status !== 'planned') {
    return `${b.actual_minutes} / ${b.planned_minutes}m`
  }
  return `${b.planned_minutes}m`
}

/** The day's blocks in order, with inline Start / Skip on planned ones. `compact` hides place/intention. */
export function PlanBlockList({ dayKey, compact = false }: { dayKey?: string; compact?: boolean }) {
  const plan = usePlan(dayKey)
  const tracks = useTracks(true)
  const session = useCurrentSession()
  const start = useStartBlock()
  const navigate = useNavigate()
  const { toast } = useToast()
  const [skipping, setSkipping] = useState<BlockOut | null>(null)
  const [reviewing, setReviewing] = useState(false)
  const summary = useReviewSummary()
  const dueLabel = reviewDueLabel(summary.data?.due_today)

  if (plan.isLoading) return <p className="text-sm text-muted">Loading the plan…</p>
  if (plan.isError) return <p className="text-sm text-bad">Could not load the plan.</p>
  const blocks = plan.data?.blocks ?? []
  if (blocks.length === 0) {
    return (
      <p className="text-sm text-muted">
        No blocks planned.{' '}
        <Link to="/planner" className="text-accent hover:underline">
          Plan the day
        </Link>
      </p>
    )
  }

  const nextId = blocks.find((b) => b.status === 'planned' && b.track_key)?.id
  const sessionOpen = Boolean(session.data)

  const startBlock = (b: BlockOut) =>
    start.mutate(b.id, {
      onSuccess: (started) => {
        toast(`Started: ${started.action}`, 'ok')
        navigate('/focus')
      },
    })

  return (
    <>
      <ul className="divide-y divide-border">
        {blocks.map((b) => (
          <li
            key={b.id}
            className={`flex items-start gap-3 py-2 ${b.id === nextId ? 'border-l-2 border-accent pl-2' : ''}`}
          >
            <span className="w-24 shrink-0 pt-0.5 font-mono text-xs text-muted">
              {hhmm(b.start_time)}–{hhmm(b.end_time)}
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                {b.track_key ? (
                  <TrackBadge trackKey={b.track_key} tracks={tracks.data} className="shrink-0" />
                ) : null}
                {b.kind !== 'focus' ? (
                  <span className="shrink-0 rounded border border-border px-1 text-[10px] uppercase tracking-wide text-muted">
                    {b.kind}
                  </span>
                ) : null}
                <span className="min-w-0 truncate text-sm">{b.action}</span>
                {b.kind === 'review' && dueLabel ? (
                  <span className="shrink-0 text-xs text-muted">{dueLabel}</span>
                ) : null}
              </div>
              {!compact ? (
                <p className="mt-0.5 truncate text-xs text-muted">
                  {b.implementation_intention}
                  {b.skip_note ? ` — “${b.skip_note}”` : ''}
                </p>
              ) : null}
            </div>
            <span className="w-16 shrink-0 pt-0.5 text-right font-mono text-xs text-muted">
              {minutesLabel(b)}
            </span>
            <StatusPill status={b.status} skipReason={b.skip_reason} className="shrink-0" />
            <span className="flex w-40 shrink-0 justify-end gap-1.5">
              {b.status === 'planned' ? (
                <>
                  {b.track_key ? (
                    <Button
                      variant="ghost"
                      className="px-2 py-0.5 text-xs"
                      disabled={sessionOpen || start.isPending}
                      title={sessionOpen ? 'A session is already running' : undefined}
                      onClick={() => startBlock(b)}
                    >
                      Start
                    </Button>
                  ) : null}
                  {b.kind === 'review' ? (
                    <Button
                      variant="ghost"
                      className="px-2 py-0.5 text-xs"
                      onClick={() => setReviewing(true)}
                    >
                      Review
                    </Button>
                  ) : null}
                  <Button
                    variant="ghost"
                    className="px-2 py-0.5 text-xs"
                    onClick={() => setSkipping(b)}
                  >
                    Skip
                  </Button>
                </>
              ) : null}
            </span>
          </li>
        ))}
      </ul>
      <ReviewDialog open={reviewing} onClose={() => setReviewing(false)} />
      <SkipDialog block={skipping} open={skipping !== null} onClose={() => setSkipping(null)} />
    </>
  )
}
