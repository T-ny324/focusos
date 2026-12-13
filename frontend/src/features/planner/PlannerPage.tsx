import { useState } from 'react'
import { Button, Card, Dialog, Kbd, useToast } from '@/components/ui'
import { ReviewDialog } from '@/features/practice'
import { usePrefs, useHealth } from '@/features/settings'
import { useTracks } from '@/features/tracks'
import { formatDayKey, todayKey } from '@/lib/time'
import { useCompletionStats, useCopyPlan, useDeletePlan, useMvdStatus, usePlan } from './api'
import { usePlannerHotkey } from './hotkeys'
import { useDraftFlow } from './useDraftFlow'
import { PlanEditor } from './PlanEditor'
import { firstPlanned, shiftDayKey } from './plan'
import type { CompletionStats, MvdStatus } from './types'

function fmt(n: number): string {
  return Number.isInteger(n) ? String(n) : n.toFixed(1)
}

function MvdCard({ mvd }: { mvd: MvdStatus | undefined }) {
  return (
    <Card
      title="Minimum viable day"
      action={
        mvd ? (
          <span className={`text-xs ${mvd.met ? 'text-ok' : 'text-warn'}`}>
            {mvd.met ? 'met' : 'not yet'}
          </span>
        ) : null
      }
    >
      {!mvd ? (
        <p className="text-sm text-muted">Loading…</p>
      ) : mvd.requirements.length === 0 ? (
        <p className="text-sm text-muted">No requirements configured (met by default).</p>
      ) : (
        <ul className="space-y-1.5">
          {mvd.requirements.map((r) => (
            <li key={r.label} className="flex items-center gap-2 text-sm">
              <span className={r.met ? 'text-ok' : 'text-muted'}>{r.met ? '✓' : '○'}</span>
              <span className="flex-1">{r.label}</span>
              <span className="font-mono text-xs text-muted">
                {fmt(r.actual)} / {fmt(r.target)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

function StatsCard({ stats }: { stats: CompletionStats | undefined }) {
  return (
    <Card title="Last 7 days">
      {!stats ? (
        <p className="text-sm text-muted">Loading…</p>
      ) : stats.planned === 0 ? (
        <p className="text-sm text-muted">No blocks planned in this period.</p>
      ) : (
        <div className="space-y-2 text-sm">
          <div className="flex items-baseline gap-2">
            <span className="font-mono text-2xl">{Math.round(stats.completion_rate * 100)}%</span>
            <span className="text-xs text-muted">completion (partial counts half)</span>
          </div>
          <div className="font-mono text-xs text-muted">
            {stats.done} done · {stats.partial} partial · {stats.skipped} skipped
            {stats.moved > 0 ? ` · ${stats.moved} carried over` : ''} of {stats.planned} ·{' '}
            {stats.actual_minutes} / {stats.planned_minutes} min
          </div>
          {stats.top_skip_reasons.length > 0 ? (
            <div className="text-xs text-muted">
              Skips: {stats.top_skip_reasons.map(([reason, n]) => `${reason} ×${n}`).join(' · ')}
            </div>
          ) : null}
        </div>
      )}
    </Card>
  )
}

export function PlannerPage() {
  const health = useHealth()
  const today = health.data?.day_key ?? todayKey()
  const [selected, setSelected] = useState<string | null>(null)
  const dayKey = selected ?? today
  const shift = (days: number) => setSelected(shiftDayKey(dayKey, days))

  const plan = usePlan(dayKey)
  const tracks = useTracks()
  const prefs = usePrefs()
  const mvd = useMvdStatus(dayKey)
  const stats = useCompletionStats(shiftDayKey(today, -6), today)

  usePlannerHotkey('left', () => shift(-1), 'Previous day')
  usePlannerHotkey('right', () => shift(1), 'Next day')
  usePlannerHotkey('t', () => setSelected(null), 'Jump to today')
  const copy = useCopyPlan()
  const { toast } = useToast()
  const copyFromPrevious = () =>
    copy.mutate(
      { from_day_key: shiftDayKey(dayKey, -1), to_day_key: dayKey },
      { onSuccess: (p) => toast(`Copied ${p.blocks.length} block(s) from the previous day`, 'ok') },
    )
  const copyToNext = () =>
    copy.mutate(
      { from_day_key: dayKey, to_day_key: shiftDayKey(dayKey, 1) },
      {
        onSuccess: (p) => {
          toast(`Copied to ${formatDayKey(p.day_key)} (${p.blocks.length} blocks)`, 'ok')
          setSelected(p.day_key)
        },
      },
    )
  usePlannerHotkey('c', copyFromPrevious, 'Copy plan from previous day')
  const draft = useDraftFlow()
  const [generation, setGeneration] = useState(0)
  const generateDraft = () => draft.generate({ day_key: dayKey }, () => setGeneration((g) => g + 1))
  // `shift+g` is not expressible in the registry (shift is dropped for printable keys), so mod+g.
  usePlannerHotkey('mod+g', generateDraft, 'Generate a draft plan for this day')
  const [reviewing, setReviewing] = useState(false)
  const nextBlock = plan.data ? firstPlanned(plan.data.blocks) : undefined
  usePlannerHotkey(
    'r',
    () => {
      if (nextBlock?.kind === 'review') setReviewing(true)
    },
    'Review due questions (when the next block is a review block)',
  )
  const remove = useDeletePlan()
  const [confirmDelete, setConfirmDelete] = useState(false)
  const deletePlan = () =>
    remove.mutate(dayKey, {
      onSuccess: () => {
        setConfirmDelete(false)
        toast(`Deleted the plan for ${formatDayKey(dayKey)}`, 'ok')
      },
    })

  const ready = plan.isSuccess && tracks.isSuccess && prefs.isSuccess

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <h1 className="text-lg font-semibold">Planner</h1>
        <div className="flex items-center gap-1.5 sm:ml-4">
          <Button className="px-2 py-0.5" aria-label="Previous day" onClick={() => shift(-1)}>
            ◀
          </Button>
          <span className="w-32 text-center text-sm">
            {formatDayKey(dayKey)}
            {dayKey === today ? <span className="ml-1 text-xs text-muted">today</span> : null}
          </span>
          <Button className="px-2 py-0.5" aria-label="Next day" onClick={() => shift(1)}>
            ▶
          </Button>
          {dayKey !== today ? (
            <Button className="px-2 py-0.5 text-xs" hotkey="t" onClick={() => setSelected(null)}>
              Today
            </Button>
          ) : null}
        </div>
        <div className="flex w-full flex-wrap items-center gap-1.5 sm:ml-auto sm:w-auto">
          <Button
            className="px-2 py-0.5 text-xs"
            hotkey="c"
            disabled={copy.isPending}
            title="Append the previous day's blocks to this day"
            onClick={copyFromPrevious}
          >
            ← Copy from previous day
          </Button>
          <Button
            className="px-2 py-0.5 text-xs"
            disabled={copy.isPending || !plan.data}
            title="Append this day's blocks to the next day and go there"
            onClick={copyToNext}
          >
            Copy to next day →
          </Button>
          <Button
            className="px-2 py-0.5 text-xs"
            hotkey="mod+g"
            disabled={draft.pending}
            title="Rule-based draft from your tracks, due reviews and budget. Not a recommendation."
            onClick={generateDraft}
          >
            Generate draft
          </Button>
          <Button
            variant="danger"
            className="px-2 py-0.5 text-xs"
            disabled={!plan.data || remove.isPending}
            title="Delete this day's plan and all its blocks"
            onClick={() => setConfirmDelete(true)}
          >
            Delete plan
          </Button>
          {nextBlock?.kind === 'review' ? (
            <Button
              className="px-2 py-0.5 text-xs"
              hotkey="r"
              onClick={() => setReviewing(true)}
              title="Review due questions"
            >
              Review due
            </Button>
          ) : null}
          <span className="ml-2 text-xs text-muted pointer-coarse:hidden">
            <Kbd>left</Kbd> <Kbd>right</Kbd> change day
          </span>
        </div>
      </header>
      {draft.dialog}
      <ReviewDialog open={reviewing} onClose={() => setReviewing(false)} />
      <Dialog
        open={confirmDelete}
        onClose={() => setConfirmDelete(false)}
        title={`Delete the plan for ${formatDayKey(dayKey)}?`}
        footer={
          <>
            <Button onClick={() => setConfirmDelete(false)}>Cancel</Button>
            <Button variant="danger" autoFocus onClick={deletePlan} disabled={remove.isPending}>
              Delete
            </Button>
          </>
        }
      >
        <p className="text-sm text-muted">
          Every block of that day goes, including done and skipped ones, so the day drops out of the
          completion stats. A running session blocks this until it is finished.
        </p>
      </Dialog>

      {plan.isError || tracks.isError || prefs.isError ? (
        <p className="text-sm text-bad">Could not load the planner data.</p>
      ) : !ready ? (
        <p className="text-sm text-muted">Loading…</p>
      ) : (
        <PlanEditor
          key={`${dayKey}:${generation}`}
          dayKey={dayKey}
          plan={plan.data}
          tracks={tracks.data}
          windowStart={prefs.data.plan_window.start}
          presets={prefs.data.presets}
        />
      )}

      <div className="grid gap-4 md:grid-cols-2">
        <MvdCard mvd={mvd.data} />
        <StatsCard stats={stats.data} />
      </div>
    </div>
  )
}
