import { useState } from 'react'
import { Select } from '@/components/ui'
import { addItemTargets, coverageLine, overdueLabel } from './day'
import type { DayBlockOut, DayPlanView } from './types'

/** "Due today: N · scheduled M · covered K", expandable to the unscheduled items. */
export function CoveragePanel({
  view,
  onAdd,
  busy,
}: {
  view: DayPlanView
  onAdd: (block: DayBlockOut, attemptId: number) => void
  busy: boolean
}) {
  const [open, setOpen] = useState(false)
  const { coverage } = view
  const targets = addItemTargets(view.blocks)
  const unscheduled = coverage.unscheduled
  if (coverage.due_items_total === 0 && coverage.covered === 0 && unscheduled.length === 0) {
    return null
  }

  return (
    <div className="mt-3 border-t border-border pt-2 text-xs">
      <div className="flex items-center gap-2 text-muted">
        <span>{coverageLine(coverage, view.is_today)}</span>
        {unscheduled.length > 0 ? (
          <button
            type="button"
            aria-expanded={open}
            className="text-accent hover:underline"
            onClick={() => setOpen((v) => !v)}
          >
            {open ? 'Hide' : `${unscheduled.length} unscheduled`}
          </button>
        ) : null}
      </div>
      {open ? (
        <ul className="mt-1 space-y-1">
          {unscheduled.map((it) => {
            const overdue = overdueLabel(it)
            return (
              <li key={it.attempt_id} className="flex flex-wrap items-center gap-2">
                <span className="shrink-0 text-muted">{it.track}</span>
                <span className="min-w-0 flex-1 truncate">
                  {it.topic} · {it.item}
                </span>
                <span className="shrink-0 font-mono text-muted">{it.next_due}</span>
                {overdue ? <span className="shrink-0 text-warn">{overdue}</span> : null}
                <Select
                  className="w-full shrink-0 py-0.5 text-xs sm:w-44"
                  aria-label={`Add ${it.item} to a block`}
                  disabled={busy || targets.length === 0}
                  options={targets}
                  placeholder="add to block…"
                  value=""
                  onChange={(e) => {
                    const block = view.blocks.find((b) => String(b.id) === e.target.value)
                    if (block) onAdd(block, it.attempt_id)
                  }}
                />
              </li>
            )
          })}
        </ul>
      ) : null}
    </div>
  )
}
