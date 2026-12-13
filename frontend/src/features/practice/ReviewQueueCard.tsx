import { Button, Card } from '@/components/ui'
import { useReviewSummary } from './api'

/** Review-queue numbers for the Practice page, with the entry point to review mode. */
export function ReviewQueueCard({ onReview }: { onReview: () => void }) {
  const summary = useReviewSummary()
  const s = summary.data
  return (
    <Card title="Review queue">
      {summary.isError ? (
        <p className="text-sm text-bad">Can't load the review queue.</p>
      ) : (
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm">
            <Num label="Due today" value={s?.due_today} />
            <Num label="Due tomorrow" value={s?.due_tomorrow} />
            <Num label="In queue" value={s?.total_items} />
            <Num label="Reviewed today" value={s?.reviewed_today} />
          </div>
          <div className="flex items-center gap-3">
            {s && s.due_today === 0 ? (
              <span className="text-xs text-muted">
                {s.total_items === 0
                  ? 'Failed or hinted questions are added automatically.'
                  : 'Nothing due today.'}
              </span>
            ) : null}
            <Button variant="primary" hotkey="r" onClick={onReview}>
              Review
            </Button>
          </div>
        </div>
      )}
    </Card>
  )
}

function Num({ label, value }: { label: string; value: number | undefined }) {
  return (
    <div>
      <div className="text-[11px] uppercase tracking-wider text-muted">{label}</div>
      <div className="font-mono text-base font-semibold">{value ?? '–'}</div>
    </div>
  )
}
