import { useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { Button, Card, Field, Kbd, RatingPicker, inputClass, useToast } from '@/components/ui'
import { useHotkey } from '@/lib/hotkeys'
import { useDayReview, useShutdown } from './api'
import { useLatestRef } from './hooks'
import {
  RATING_LABELS,
  cleanTop3,
  formatTimeOfDay,
  padTop3,
  ratingDots,
  ratingLabel,
  type Top3Slots,
} from './ritual'
import { TopThreeInputs } from './TopThreeInputs'
import type { DayReviewOut } from './types'

/**
 * Evening shutdown (< 3 min): rate the day 1–5, one lesson, tomorrow's top 3, optional notes.
 * Once `shutdown_at` is set it shows the rating, lesson and tomorrow's list with an Edit link.
 *
 * Keyboard flow: with `active`, a digit sets the rating and moves the caret to the lesson; Enter
 * walks down tomorrow's slots into notes; mod+enter submits. When the rating is already set
 * (editing) the lesson is focused directly.
 */
export function ShutdownCard({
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
  const [justDone, setJustDone] = useState(false)

  if (day.isError) {
    return (
      <Card title="Shutdown">
        <p className="text-sm text-bad">Can't reach the server.</p>
      </Card>
    )
  }
  if (!day.data) {
    return (
      <Card title="Shutdown">
        <p className="text-sm text-muted">…</p>
      </Card>
    )
  }

  const done = day.data.shutdown_at !== null
  if (!done || editing) {
    return (
      <ShutdownForm
        key={day.data.day_key}
        day={day.data}
        dayKey={dayKey}
        active={active}
        autoFocus={autoFocus || editing}
        onDone={() => {
          setEditing(false)
          setJustDone(true)
        }}
        onCancel={done ? () => setEditing(false) : undefined}
      />
    )
  }
  return <ShutdownDone day={day.data} justDone={justDone} onEdit={() => setEditing(true)} />
}

function ShutdownForm({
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
  const [rating, setRating] = useState<number | null>(day.rating)
  const [lesson, setLesson] = useState(day.lesson ?? '')
  const [tomorrow, setTomorrow] = useState<Top3Slots>(() => padTop3(day.top3_tomorrow))
  const [notes, setNotes] = useState(day.notes ?? '')
  const [attempted, setAttempted] = useState(false)
  const lessonRef = useRef<HTMLTextAreaElement>(null)
  const notesRef = useRef<HTMLTextAreaElement>(null)
  const { toast } = useToast()
  const shutdown = useShutdown(dayKey)

  const ratingError = rating === null ? 'Rate the day 1–5' : ''
  const lessonError = lesson.trim() ? '' : 'One lesson is required'

  const pickRating = (n: number) => {
    setRating(n)
    lessonRef.current?.focus()
  }

  const submit = () => {
    if (shutdown.isPending) return
    setAttempted(true)
    if (rating === null || !lesson.trim()) {
      lessonRef.current?.focus()
      return
    }
    shutdown.mutate(
      {
        rating,
        lesson: lesson.trim(),
        top3_tomorrow: cleanTop3(tomorrow),
        notes: notes.trim() || null,
      },
      {
        onSuccess: () => {
          toast('Shutdown done.', 'ok')
          onDone()
        },
      },
    )
  }
  const submitRef = useLatestRef(submit)
  useHotkey('mod+enter', () => submitRef.current(), 'Submit shutdown', {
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

  return (
    <Card
      title="Shutdown"
      action={
        day.shutdown_at ? (
          <span className="text-xs text-muted">done at {formatTimeOfDay(day.shutdown_at)}</span>
        ) : null
      }
    >
      <form onSubmit={onSubmit} onKeyDown={onKeyDown} className="space-y-3">
        <div>
          <div className="mb-1 text-xs font-medium text-muted">How was today?</div>
          <RatingPicker
            value={rating}
            onChange={pickRating}
            labels={[...RATING_LABELS]}
            hotkeys={active}
          />
          <p className={`mt-1 text-xs ${attempted && ratingError ? 'text-bad' : 'text-muted'}`}>
            {attempted && ratingError ? (
              ratingError
            ) : (
              <span className="pointer-coarse:hidden">press 1–5</span>
            )}
          </p>
        </div>

        <Field label="One lesson from today" error={attempted ? lessonError : undefined}>
          <textarea
            ref={lessonRef}
            className={`${inputClass} resize-y`}
            rows={2}
            value={lesson}
            onChange={(e) => setLesson(e.target.value)}
            autoFocus={autoFocus && day.rating !== null}
            maxLength={500}
            placeholder="What would I tell yesterday-me?"
          />
        </Field>

        <div>
          <div className="mb-1 text-xs font-medium text-muted">Tomorrow's top 3</div>
          <TopThreeInputs
            values={tomorrow}
            onChange={setTomorrow}
            placeholders={['The one thing that must happen', 'Second', 'Third']}
            onLastEnter={() => notesRef.current?.focus()}
          />
        </div>

        <Field label="Notes (optional)">
          <textarea
            ref={notesRef}
            className={`${inputClass} resize-y`}
            rows={2}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Anything else worth keeping"
          />
        </Field>

        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" variant="primary" hotkey="mod+enter" disabled={shutdown.isPending}>
            Finish the day
          </Button>
          {onCancel ? (
            <Button type="button" onClick={onCancel}>
              Cancel
            </Button>
          ) : null}
          <span className="text-xs text-muted pointer-coarse:hidden">
            <Kbd>enter</Kbd> next slot · writes a backup
          </span>
        </div>
      </form>
    </Card>
  )
}

function ShutdownDone({
  day,
  justDone,
  onEdit,
}: {
  day: DayReviewOut
  justDone: boolean
  onEdit: () => void
}) {
  return (
    <Card
      title="Shutdown"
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
        <span className="text-ok">✓</span> Shutdown at{' '}
        {day.shutdown_at ? formatTimeOfDay(day.shutdown_at) : '—'}
        <span className="text-muted">
          {' '}
          · <span className="font-mono">{ratingDots(day.rating)}</span> {ratingLabel(day.rating)}
        </span>
      </p>
      {day.lesson ? (
        <blockquote className="mt-2 border-l-2 border-border pl-3 text-sm">{day.lesson}</blockquote>
      ) : null}
      <div className="mt-3 text-xs font-medium text-muted">Tomorrow's top 3</div>
      {day.top3_tomorrow.length > 0 ? (
        <ol className="mt-1 list-decimal space-y-0.5 pl-5 text-sm">
          {day.top3_tomorrow.map((item, i) => (
            <li key={i}>{item}</li>
          ))}
        </ol>
      ) : (
        <p className="mt-1 text-sm text-muted">None set.</p>
      )}
      {day.notes ? (
        <p className="mt-2 text-xs whitespace-pre-wrap text-muted">{day.notes}</p>
      ) : null}
      {justDone ? (
        <p className="mt-3 border-t border-border pt-2 text-xs text-muted">
          The Coach's observation will appear on Today and Agents when ready.
        </p>
      ) : null}
    </Card>
  )
}
