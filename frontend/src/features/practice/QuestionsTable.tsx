import { MathText, useToast } from '@/components/ui'
import { useDeleteQuestion, useEnqueue } from './api'
import { KIND_SHORT, OUTCOME_CLASS, OUTCOME_LABELS } from './labels'
import { formatMins, formatTimeOfDay } from './stats'
import type { QuestionOut } from './types'

const ICON_BTN =
  'px-1 text-muted hover:text-fg disabled:opacity-40 pointer-coarse:min-h-11 pointer-coarse:min-w-11 pointer-coarse:text-lg'

/** Today's log, newest first. Click a row to edit; the × deletes immediately (with a toast). */
export function QuestionsTable({
  questions,
  onEdit,
}: {
  questions: QuestionOut[]
  onEdit: (question: QuestionOut) => void
}) {
  const del = useDeleteQuestion()
  const enqueue = useEnqueue()
  const { toast } = useToast()

  if (questions.length === 0) {
    return <p className="text-sm text-muted">Nothing logged today yet.</p>
  }
  const actions = (q: QuestionOut) => (
    <>
      {q.review_item_id === null ? (
        <button
          type="button"
          aria-label={`Add ${q.title ?? q.source} to review queue`}
          title="Add to review queue"
          disabled={enqueue.isPending}
          className={ICON_BTN}
          onClick={(e) => {
            e.stopPropagation()
            enqueue.mutate(q.id, {
              onSuccess: () => toast(`Added to review queue · ${q.title ?? q.source}`),
            })
          }}
        >
          ↻
        </button>
      ) : null}
      <button
        type="button"
        aria-label={`Delete ${q.title ?? q.source}`}
        title="Delete"
        disabled={del.isPending}
        className={`${ICON_BTN} hover:text-bad`}
        onClick={(e) => {
          e.stopPropagation()
          del.mutate(q.id, {
            onSuccess: () => toast(`Deleted · ${q.title ?? q.source}`),
          })
        }}
      >
        ×
      </button>
    </>
  )
  return (
    <>
      <ul className="divide-y divide-border text-sm sm:hidden">
        {questions.map((q) => (
          <li key={q.id} className="flex items-start gap-2 py-2" onClick={() => onEdit(q)}>
            <div className="min-w-0 flex-1 space-y-1">
              <div>
                <span className="text-muted">{q.source}</span>
                {q.title ? <span> · {q.title}</span> : null}
                {q.review_item_id !== null ? <span className="text-xs text-accent"> ↻</span> : null}
              </div>
              <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
                <span className="font-mono">{formatTimeOfDay(q.logged_at)}</span>
                <span>{KIND_SHORT[q.kind]}</span>
                <span className={OUTCOME_CLASS[q.outcome]}>{OUTCOME_LABELS[q.outcome]}</span>
                <span className="font-mono">d{q.difficulty}</span>
                <span className="font-mono">{formatMins(q.time_minutes)}</span>
                {q.topics.map((t) => (
                  <span key={t} className="rounded border border-border px-1.5 py-0.5">
                    {t}
                  </span>
                ))}
              </div>
              {q.insight ? (
                <MathText text={q.insight} compact className="line-clamp-2 text-xs text-muted" />
              ) : null}
            </div>
            <div className="flex shrink-0">{actions(q)}</div>
          </li>
        ))}
      </ul>
      <table className="hidden w-full text-sm sm:table">
        <thead>
          <tr className="text-left text-[11px] uppercase tracking-wider text-muted">
            <th className="pr-2 pb-1.5 font-medium">Time</th>
            <th className="pr-2 pb-1.5 font-medium">Kind</th>
            <th className="pr-2 pb-1.5 font-medium">Question</th>
            <th className="pr-2 pb-1.5 font-medium">Topics</th>
            <th className="pr-2 pb-1.5 text-right font-medium">Diff</th>
            <th className="pr-2 pb-1.5 font-medium">Outcome</th>
            <th className="pr-2 pb-1.5 text-right font-medium">Min</th>
            <th className="pr-2 pb-1.5 font-medium">Insight</th>
            <th className="pb-1.5" />
          </tr>
        </thead>
        <tbody>
          {questions.map((q) => (
            <tr
              key={q.id}
              onClick={() => onEdit(q)}
              className="cursor-pointer border-t border-border align-top hover:bg-panel-2"
              title="Click to edit"
            >
              <td className="py-1.5 pr-2 font-mono text-xs text-muted">
                {formatTimeOfDay(q.logged_at)}
              </td>
              <td className="py-1.5 pr-2 text-xs text-muted">{KIND_SHORT[q.kind]}</td>
              <td className="py-1.5 pr-2">
                <span className="text-muted">{q.source}</span>
                {q.title ? <span> · {q.title}</span> : null}
                {q.language ? <span className="text-xs text-muted"> · {q.language}</span> : null}
                {q.review_item_id !== null ? (
                  <span className="text-xs text-accent" title="In the review queue">
                    {' '}
                    ↻
                  </span>
                ) : null}
              </td>
              <td className="py-1.5 pr-2">
                <div className="flex flex-wrap gap-1">
                  {q.topics.map((t) => (
                    <span
                      key={t}
                      className="rounded border border-border px-1.5 py-0.5 text-xs text-muted"
                    >
                      {t}
                    </span>
                  ))}
                </div>
              </td>
              <td className="py-1.5 pr-2 text-right font-mono">{q.difficulty}</td>
              <td className={`py-1.5 pr-2 ${OUTCOME_CLASS[q.outcome]}`}>
                {OUTCOME_LABELS[q.outcome]}
              </td>
              <td className="py-1.5 pr-2 text-right font-mono">{formatMins(q.time_minutes)}</td>
              <td
                className="max-w-[14rem] py-1.5 pr-2 text-xs text-muted"
                title={q.insight ?? undefined}
              >
                {q.insight ? <MathText text={q.insight} compact className="line-clamp-2" /> : null}
              </td>
              <td className="py-1.5 text-right whitespace-nowrap">{actions(q)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  )
}
