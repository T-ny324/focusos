import { useEffect, useState } from 'react'
import { Button, Dialog, Kbd, MathText } from '@/components/ui'
import { useHotkey } from '@/lib/hotkeys'
import { useDequeue, useDueReviews, useReviewItem, useReviewSummary } from './api'
import { KIND_LABELS, OUTCOME_CLASS, OUTCOME_LABELS } from './labels'
import { formatInterval, queueProgress, REVIEW_KEYS, REVIEW_RESULTS, resultForKey } from './reviews'
import type { ReviewResult } from './types'

const RESULT_LABELS: Record<ReviewResult, string> = {
  again: 'Again',
  hard: 'Hard',
  good: 'Good',
  easy: 'Easy',
}

/**
 * Review mode: one due question at a time, insight hidden until `space`, then 1–4 (or Enter = good)
 * to rate, `x` to remove ("I know this"). The next item loads by itself.
 */
export function ReviewDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  // Mounting the session only while open resets its counters on every opening.
  return open ? <ReviewSession onClose={onClose} /> : null
}

const DROP_CONFIRM_MS = 2000

function ReviewSession({ onClose }: { onClose: () => void }) {
  const open = true
  const due = useDueReviews(undefined, 500)
  const rate = useReviewItem()
  const dequeue = useDequeue()
  // Ids rated/dropped this session: removed from the local queue at once so the same item can never
  // be handled twice, even while the server round-trip and refetch are still in flight.
  const [doneIds, setDoneIds] = useState<ReadonlySet<number>>(new Set())
  const [revealedId, setRevealedId] = useState<number | null>(null)
  const [dropArmedId, setDropArmedId] = useState<number | null>(null)

  const queue = (due.data ?? []).filter((q) => !doneIds.has(q.id))
  const item = queue[0]
  const itemId = item?.id
  const busy = rate.isPending || dequeue.isPending
  const handled = doneIds.size

  const insight = item?.question.insight?.trim() ?? ''
  const shown =
    (itemId !== undefined && revealedId === itemId) || (item !== undefined && insight === '')
  const active = open && item !== undefined && !busy

  // The "x again" confirmation expires after 2 s or when the item changes.
  useEffect(() => {
    if (dropArmedId === null) return
    const t = setTimeout(() => setDropArmedId(null), DROP_CONFIRM_MS)
    return () => clearTimeout(t)
  }, [dropArmedId])

  function markDone(id: number) {
    setDoneIds((s) => new Set(s).add(id))
  }
  function unmarkDone(id: number) {
    setDoneIds((s) => {
      const n = new Set(s)
      n.delete(id)
      return n
    })
  }

  function submit(result: ReviewResult) {
    if (!item || !shown || busy) return
    const id = item.id
    markDone(id)
    rate.mutate({ id, body: { result } }, { onError: () => unmarkDone(id) })
  }

  function drop() {
    if (!item || busy) return
    if (dropArmedId !== item.id) {
      setDropArmedId(item.id)
      return
    }
    const id = item.id
    setDropArmedId(null)
    markDone(id)
    dequeue.mutate(id, { onError: () => unmarkDone(id) })
  }

  useHotkey(
    'space',
    (e) => {
      e.preventDefault()
      setRevealedId(itemId ?? null)
    },
    'Reveal the insight',
    { group: 'Review', enabled: active && !shown, scope: 'modal' },
  )
  useHotkey(
    'enter',
    (e) => {
      e.preventDefault()
      const r = resultForKey('enter')
      if (shown && r) submit(r)
      else setRevealedId(itemId ?? null)
    },
    'Rate good (reveals first if hidden)',
    { group: 'Review', enabled: active, scope: 'modal' },
  )
  for (const r of REVIEW_RESULTS) {
    // eslint-disable-next-line react-hooks/rules-of-hooks -- fixed-length constant list
    useHotkey(REVIEW_KEYS[r], () => submit(r), `Review: ${RESULT_LABELS[r].toLowerCase()}`, {
      group: 'Review',
      enabled: active && shown,
      scope: 'modal',
    })
  }
  useHotkey('x', drop, 'Remove from review queue (press twice)', {
    group: 'Review',
    enabled: active,
    scope: 'modal',
  })

  const total = handled + queue.length
  const title = item ? queueProgress(handled, total) : 'Review'

  return (
    <Dialog open={open} onClose={onClose} title={title} width="max-w-2xl">
      {due.isError ? (
        <p className="text-sm text-bad">Can't load the review queue.</p>
      ) : due.isPending ? (
        <p className="text-sm text-muted">Loading…</p>
      ) : !item ? (
        <Empty handled={handled} />
      ) : (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-x-2 text-xs text-muted">
            <span>{KIND_LABELS[item.question.kind]}</span>
            <span>· difficulty {item.question.difficulty}</span>
            <span>
              · first time{' '}
              <span className={OUTCOME_CLASS[item.question.outcome]}>
                {OUTCOME_LABELS[item.question.outcome].toLowerCase()}
              </span>
            </span>
            <span>
              · {item.reps === 0 ? 'new' : `${item.reps} reps`}
              {item.lapses > 0 ? `, ${item.lapses} lapses` : ''}
            </span>
          </div>
          <div className="text-base">
            <span className="text-muted">{item.question.source}</span>
            {item.question.title ? <span> · {item.question.title}</span> : null}
          </div>
          {item.question.topics.length > 0 ? (
            <div className="flex flex-wrap gap-1">
              {item.question.topics.map((t) => (
                <span
                  key={t}
                  className="rounded border border-border px-1.5 py-0.5 text-xs text-muted"
                >
                  {t}
                </span>
              ))}
            </div>
          ) : null}

          <div className="min-h-24 rounded-md border border-border bg-panel-2 p-3 text-sm">
            {insight === '' ? (
              <p className="text-muted">No insight was saved for this question.</p>
            ) : shown ? (
              <MathText text={insight} />
            ) : (
              <p className="text-muted">
                Recall the key insight, then{' '}
                <span className="pointer-coarse:hidden">
                  press <Kbd>space</Kbd>
                </span>
                <span className="hidden pointer-coarse:inline">tap Show insight</span> to check.
              </p>
            )}
          </div>

          {!shown ? (
            <Button
              className="hidden w-full justify-center pointer-coarse:flex"
              hotkey="space"
              disabled={busy}
              onClick={() => setRevealedId(itemId ?? null)}
            >
              Show insight
            </Button>
          ) : null}
          <div className="flex flex-wrap items-center gap-2">
            {REVIEW_RESULTS.map((r) => (
              <Button
                key={r}
                variant={r === 'good' ? 'primary' : 'ghost'}
                hotkey={REVIEW_KEYS[r]}
                disabled={!shown || busy}
                onClick={() => submit(r)}
              >
                {RESULT_LABELS[r]}
              </Button>
            ))}
            <span className="hidden flex-1 sm:block" />
            <Button variant="ghost" hotkey="x" disabled={busy} onClick={drop}>
              {dropArmedId === item.id ? (
                <>
                  <span className="pointer-coarse:hidden">Press x again to confirm</span>
                  <span className="hidden pointer-coarse:inline">Tap again to confirm</span>
                </>
              ) : (
                'I know this'
              )}
            </Button>
          </div>
          {dropArmedId === item.id ? (
            <p className="text-xs text-warn pointer-coarse:hidden">
              Press <Kbd>x</Kbd> again to drop this from the queue
            </p>
          ) : null}
          <p className="text-xs text-muted">
            Currently every {formatInterval(item.interval_days)}
            <span className="pointer-coarse:hidden">
              {' '}
              · <Kbd>enter</Kbd> = good
            </span>
          </p>
        </div>
      )}
    </Dialog>
  )
}

function Empty({ handled }: { handled: number }) {
  const s = useReviewSummary().data
  return (
    <div className="space-y-1 text-sm">
      <p className="font-medium">Nothing due</p>
      {handled > 0 ? <p className="text-muted">Done: {handled} reviewed this session.</p> : null}
      {s ? (
        <p className="text-muted">
          {s.due_tomorrow} due tomorrow · {s.total_items} in the queue · {s.reviewed_today} reviewed
          today
        </p>
      ) : null}
    </div>
  )
}
