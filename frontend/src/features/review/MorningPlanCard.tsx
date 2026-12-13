import { useState, type FormEvent, type KeyboardEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button, Card, Kbd, RatingPicker, useToast } from '@/components/ui'
import { useDraftFlow } from '@/features/planner'
import { useHotkey } from '@/lib/hotkeys'
import { useDayReview, useMorningPlan } from './api'
import { useLatestRef } from './hooks'
import { cleanTop3, formatTimeOfDay, padTop3, type Top3Slots } from './ritual'
import { TopThreeInputs } from './TopThreeInputs'
import type { DayReviewOut } from './types'

/**
 * Morning plan (< 2 min): top 3 for today (pre-filled by the server from last night's
 * `top3_tomorrow`) and optional energy 1–5. Once `morning_done_at` is set it shows
 * "Planned at HH:MM" with an Edit link that reopens the form.
 *
 * `active` gates the digit (energy) and mod+enter hotkeys so two cards on one page don't fight;
 * `autoFocus` puts the caret in the first slot on mount (Edit always focuses).
 */
export function MorningPlanCard({
  dayKey,
  active = true,
  autoFocus = false,
}: {
  dayKey?: string
  active?: boolean
  autoFocus?: boolean
}) {
  const day = useDayReview(dayKey)
  const [editing, setEditing] = useState(false)

  if (day.isError) {
    return (
      <Card title="Morning plan">
        <p className="text-sm text-bad">Can't reach the server.</p>
      </Card>
    )
  }
  if (!day.data) {
    return (
      <Card title="Morning plan">
        <p className="text-sm text-muted">…</p>
      </Card>
    )
  }

  const done = day.data.morning_done_at !== null
  if (!done || editing) {
    return (
      <MorningPlanForm
        key={day.data.day_key}
        day={day.data}
        dayKey={dayKey}
        active={active}
        autoFocus={autoFocus || editing}
        onDone={() => setEditing(false)}
        onCancel={done ? () => setEditing(false) : undefined}
      />
    )
  }
  return (
    <MorningPlanDone
      day={day.data}
      dayKey={dayKey}
      active={active}
      onEdit={() => setEditing(true)}
    />
  )
}

/** Secondary action once the top 3 is saved: button, or `mod+g` while this card is `active`. */
function DraftFromTop3({
  top3,
  dayKey,
  active,
}: {
  top3: string[]
  dayKey?: string
  active: boolean
}) {
  const draft = useDraftFlow()
  const navigate = useNavigate()
  const run = () => draft.generate({ day_key: dayKey ?? null, top3 }, () => navigate('/planner'))
  const runRef = useLatestRef(run)
  useHotkey('mod+g', () => runRef.current(), 'Draft the day from these', {
    group: 'Review',
    enabled: active,
  })
  return (
    <div className="mt-3 space-y-1">
      <Button type="button" hotkey="mod+g" disabled={draft.pending} onClick={run}>
        Draft the day from these →
      </Button>
      <p className="text-xs text-muted">
        A rule-based draft from your tracks, due reviews and budget. It is not a recommendation;
        edit it in the planner.
      </p>
      {draft.dialog}
    </div>
  )
}

function MorningPlanForm({
  day,
  dayKey,
  active,
  autoFocus,
  onDone,
  onCancel,
}: {
  day: DayReviewOut
  dayKey?: string
  active: boolean
  autoFocus: boolean
  onDone: () => void
  onCancel?: () => void
}) {
  const [top3, setTop3] = useState<Top3Slots>(() => padTop3(day.top3))
  const [energy, setEnergy] = useState<number | null>(day.energy)
  const { toast } = useToast()
  const morning = useMorningPlan(dayKey)

  const submit = () => {
    if (morning.isPending) return
    morning.mutate(
      { top3: cleanTop3(top3), energy },
      {
        onSuccess: () => {
          toast('Morning plan saved', 'ok')
          onDone()
        },
      },
    )
  }
  const submitRef = useLatestRef(submit)
  useHotkey('mod+enter', () => submitRef.current(), 'Submit morning plan', {
    group: 'Review',
    enabled: active,
  })

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    submit()
  }
  // Scoped to the form so it wins whenever the caret is inside it, whichever card is `active`.
  const onKeyDown = (e: KeyboardEvent<HTMLFormElement>) => {
    if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
      e.preventDefault()
      e.stopPropagation()
      submit()
    }
  }

  const prefilled = !day.morning_done_at && day.top3.length > 0

  return (
    <Card
      title="Morning plan"
      action={
        day.morning_done_at ? (
          <span className="text-xs text-muted">
            planned at {formatTimeOfDay(day.morning_done_at)}
          </span>
        ) : null
      }
    >
      <form onSubmit={onSubmit} onKeyDown={onKeyDown} className="space-y-3">
        <div>
          <div className="mb-1 text-xs font-medium text-muted">
            Top 3 for today
            {prefilled ? <span className="font-normal"> · from last night's shutdown</span> : null}
          </div>
          <TopThreeInputs
            values={top3}
            onChange={setTop3}
            autoFocus={autoFocus}
            placeholders={['The one thing that must happen', 'Second', 'Third']}
          />
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span className="w-12 text-xs font-medium text-muted">Energy</span>
          <RatingPicker
            value={energy}
            onChange={setEnergy}
            hotkeys={active}
            low="low"
            high="high"
          />
          {energy !== null ? (
            <button
              type="button"
              className="text-xs text-muted hover:text-fg pointer-coarse:min-h-11 pointer-coarse:px-2"
              onClick={() => setEnergy(null)}
            >
              clear
            </button>
          ) : null}
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" variant="primary" hotkey="mod+enter" disabled={morning.isPending}>
            Save plan
          </Button>
          {onCancel ? (
            <Button type="button" onClick={onCancel}>
              Cancel
            </Button>
          ) : null}
          <span className="text-xs text-muted pointer-coarse:hidden">
            <Kbd>enter</Kbd> next slot · third <Kbd>enter</Kbd> saves
          </span>
        </div>
      </form>
    </Card>
  )
}

function MorningPlanDone({
  day,
  dayKey,
  active,
  onEdit,
}: {
  day: DayReviewOut
  dayKey?: string
  active: boolean
  onEdit: () => void
}) {
  return (
    <Card
      title="Morning plan"
      action={
        <button
          type="button"
          className="text-xs text-muted hover:text-fg pointer-coarse:min-h-11 pointer-coarse:px-2"
          onClick={onEdit}
        >
          Edit
        </button>
      }
    >
      <p className="text-sm">
        <span className="text-ok">✓</span> Planned at{' '}
        {day.morning_done_at ? formatTimeOfDay(day.morning_done_at) : '—'}
        {day.energy !== null ? <span className="text-muted"> · energy {day.energy}/5</span> : null}
      </p>
      {day.top3.length > 0 ? (
        <ol className="mt-2 list-decimal space-y-0.5 pl-5 text-sm">
          {day.top3.map((item, i) => (
            <li key={i}>{item}</li>
          ))}
        </ol>
      ) : (
        <p className="mt-2 text-sm text-muted">No top 3 set.</p>
      )}
      <DraftFromTop3 top3={day.top3} dayKey={dayKey} active={active} />
    </Card>
  )
}
