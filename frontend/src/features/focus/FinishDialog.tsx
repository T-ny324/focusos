import { useState, type FormEvent } from 'react'
import {
  Button,
  Dialog,
  Field,
  Input,
  RatingPicker,
  Segmented,
  Textarea,
  useToast,
  type SegmentOption,
} from '@/components/ui'
import { trackByKey, useTracks } from '@/features/tracks'
import { formatClock, formatMinutes } from '@/lib/time'
import { useFinishSession } from './api'
import { useFocusHotkey } from './hotkeys'
import { useNow } from './tick'
import { elapsedSeconds } from './timer'
import type { SessionFinish, SessionOut, SessionOutcome } from './types'

const OUTCOMES: SegmentOption<SessionOutcome>[] = [
  { value: 'done', label: 'Done', hotkey: 's' },
  { value: 'partial', label: 'Partial', hotkey: 'p' },
  { value: 'abandoned', label: 'Abandoned', hotkey: 'a' },
]

/** `f` → rate 1–5 → s/p/a → Enter. Four keystrokes; the form remounts fresh on every open. */
export function FinishDialog({
  session,
  open,
  onClose,
}: {
  session: SessionOut
  open: boolean
  onClose: () => void
}) {
  return (
    <Dialog open={open} onClose={onClose} title="Finish session">
      <FinishForm session={session} onClose={onClose} />
    </Dialog>
  )
}

function FinishForm({ session, onClose }: { session: SessionOut; onClose: () => void }) {
  const now = useNow()
  const tracks = useTracks()
  const finish = useFinishSession()
  const { toast } = useToast()
  const [rating, setRating] = useState<number | null>(null)
  const [outcome, setOutcome] = useState<SessionOutcome | null>(null)
  const [interruptions, setInterruptions] = useState(String(session.distractions.length))
  const [notes, setNotes] = useState(session.notes ?? '')
  const [error, setError] = useState<string | null>(null)

  const track = trackByKey(tracks.data, session.track_key)
  const trackName = track?.name ?? session.track_key
  const elapsed = elapsedSeconds(session, now)

  const submit = (e?: FormEvent) => {
    e?.preventDefault()
    if (finish.isPending) return
    if (rating === null) return setError('Rate your focus: 1 (scattered) to 5 (locked in)')
    if (outcome === null) return setError('Pick an outcome: done, partial or abandoned')
    setError(null)
    const trimmed = notes.trim()
    const body: SessionFinish = {
      focus_rating: rating,
      outcome,
      interruptions: Math.max(0, Math.round(Number(interruptions) || 0)),
      ...(trimmed ? { notes: trimmed } : {}),
    }
    finish.mutate(
      { id: session.id, body },
      {
        onSuccess: (done) => {
          const planned =
            done.planned_minutes !== null ? ` (planned ${formatMinutes(done.planned_minutes)})` : ''
          toast(
            `Finished · ${formatMinutes(done.actual_minutes ?? 0)} on ${trackName}${planned} · focus ${done.focus_rating}/5`,
            'ok',
          )
          onClose()
        },
      },
    )
  }

  useFocusHotkey('s', () => setOutcome('done'), 'Outcome: done')
  useFocusHotkey('p', () => setOutcome('partial'), 'Outcome: partial')
  useFocusHotkey('a', () => setOutcome('abandoned'), 'Outcome: abandoned')
  useFocusHotkey('enter', () => submit(), 'Finish session')
  useFocusHotkey('mod+enter', () => submit(), 'Finish session', { whileTyping: true })

  return (
    <form onSubmit={submit} className="space-y-4">
      <div>
        <p className="text-sm font-medium">{session.intention}</p>
        <p className="text-xs text-muted">
          {trackName} · {formatClock(elapsed)} focused · {session.distractions.length} distraction
          {session.distractions.length === 1 ? '' : 's'}
        </p>
      </div>
      <div>
        <span className="mb-1 block text-xs font-medium text-muted">Focus</span>
        <RatingPicker
          value={rating}
          onChange={setRating}
          hotkeys
          low="scattered"
          high="locked in"
        />
      </div>
      <div>
        <span className="mb-1 block text-xs font-medium text-muted">Outcome</span>
        <Segmented options={OUTCOMES} value={outcome} onChange={setOutcome} />
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Field label="Interruptions" hint="pre-filled from the distraction log">
          <Input
            type="number"
            min={0}
            step={1}
            value={interruptions}
            onChange={(e) => setInterruptions(e.target.value)}
          />
        </Field>
        <Field label="Notes" className="sm:col-span-2">
          <Textarea
            rows={2}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="What worked, what got in the way"
          />
        </Field>
      </div>
      {error ? <p className="text-xs text-bad">{error}</p> : null}
      <div className="flex justify-end gap-2">
        <Button type="button" onClick={onClose} hotkey="esc">
          Cancel
        </Button>
        <Button type="submit" variant="primary" hotkey="enter" disabled={finish.isPending}>
          Finish
        </Button>
      </div>
    </form>
  )
}
