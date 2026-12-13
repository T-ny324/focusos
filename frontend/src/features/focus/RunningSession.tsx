import { useEffect, useState, type FormEvent } from 'react'
import { Button, Card, Input } from '@/components/ui'
import { trackByKey, useTracks } from '@/features/tracks'
import { formatClock, formatMinutes } from '@/lib/time'
import { usePauseSession, useResumeSession, useTodaySummary, useUpdateSession } from './api'
import { DistractionDialog } from './DistractionDialog'
import { FinishDialog } from './FinishDialog'
import { StateBadge } from './badges'
import { clockTime, tierText } from './format'
import { useFocusHotkey } from './hotkeys'
import { useGlobalDistractionHotkeyMounted } from './presence'
import { useNow } from './tick'
import { elapsedSeconds, endsAtMs, formatTimer, phase, presetLabel, progress } from './timer'
import type { SessionOut } from './types'

/** The open session: big clock, intention, actions, distraction log. Hotkeys live only here. */
export function RunningSession({ session }: { session: SessionOut }) {
  const now = useNow()
  const tracks = useTracks()
  const summary = useTodaySummary()
  const pause = usePauseSession()
  const resume = useResumeSession()
  const update = useUpdateSession()
  const globalDistraction = useGlobalDistractionHotkeyMounted()
  const [distractionOpen, setDistractionOpen] = useState(false)
  const [finishOpen, setFinishOpen] = useState(false)
  const [editing, setEditing] = useState(false)
  const dialogOpen = distractionOpen || finishOpen

  const track = trackByKey(tracks.data, session.track_key)
  const paused = session.state === 'paused'
  const currentPhase = phase(session, now)
  const label = formatTimer(session, now)
  const elapsed = elapsedSeconds(session, now)
  const done = progress(session, now)
  const endsAt = endsAtMs(session, now)
  const work = session.preset.work_minutes
  const busy = pause.isPending || resume.isPending

  const toggle = () => {
    if (busy) return
    if (paused) resume.mutate(session.id)
    else pause.mutate(session.id)
  }

  useFocusHotkey('space', toggle, 'Pause / resume', { enabled: !dialogOpen })
  useFocusHotkey('d', () => setDistractionOpen(true), 'Log a distraction', {
    enabled: !dialogOpen && !globalDistraction,
  })
  useFocusHotkey('f', () => setFinishOpen(true), 'Finish session', { enabled: !dialogOpen })
  useFocusHotkey('e', () => setEditing(true), 'Edit intention', {
    enabled: !dialogOpen && !editing,
  })

  // The tab title carries the clock; the original title comes back when this view unmounts.
  useEffect(() => {
    const original = document.title
    return () => {
      document.title = original
    }
  }, [])
  useEffect(() => {
    document.title = paused ? `${label} (paused) · FocusOS` : `${label} · FocusOS`
  }, [label, paused])

  const timerClass = currentPhase === 'overtime' ? 'text-warn' : paused ? 'text-muted' : 'text-fg'
  const subline = paused
    ? `Paused ${session.paused_at ? formatClock((now - new Date(session.paused_at).getTime()) / 1000) : ''} · ${formatClock(elapsed)} focused so far`
    : currentPhase === 'free'
      ? 'Free run · no planned end · finish when you are done'
      : currentPhase === 'overtime'
        ? `Past the ${work} min block · the timer will not stop on its own · finish when done`
        : `${work} min block · ends ${endsAt !== null ? clockTime(endsAt) : '—'}`
  const distractions = [...session.distractions].reverse()
  const today = summary.data

  return (
    <div className="space-y-4">
      <header className="min-w-0">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
          <StateBadge state={session.state} />
          <span>·</span>
          <span className={`font-medium ${tierText(track?.tier)}`}>
            {track?.name ?? session.track_key}
          </span>
          <span>·</span>
          <span>{presetLabel(session.preset)}</span>
          <span>·</span>
          <span>started {clockTime(session.started_at)}</span>
          {session.plan_block_id !== null ? (
            <>
              <span>·</span>
              <span>plan block #{session.plan_block_id}</span>
            </>
          ) : null}
        </div>
        <IntentionEditor
          value={session.intention}
          editing={editing}
          saving={update.isPending}
          onStart={() => setEditing(true)}
          onStop={() => setEditing(false)}
          onSave={(intention) =>
            update.mutate(
              { id: session.id, body: { intention } },
              { onSettled: () => setEditing(false) },
            )
          }
        />
      </header>

      <Card>
        <div className="flex flex-col items-center py-4">
          <div
            className={`font-mono text-[3.75rem] leading-none sm:text-[6rem] tabular-nums ${timerClass}`}
            aria-live="off"
          >
            {label}
          </div>
          <p className="mt-3 text-xs text-muted">{subline}</p>
          {done !== null ? (
            <div
              className={`mt-4 h-1 w-full max-w-72 overflow-hidden rounded-full ${currentPhase === 'overtime' ? 'bg-warn/20' : 'bg-accent/20'}`}
              role="meter"
              aria-valuemin={0}
              aria-valuemax={1}
              aria-valuenow={done}
              aria-label="Block progress"
            >
              <div
                className={`h-full rounded-full ${currentPhase === 'overtime' ? 'bg-warn' : 'bg-accent'}`}
                style={{ width: `${Math.round(done * 100)}%` }}
              />
            </div>
          ) : null}
        </div>
        <div className="mt-2 flex flex-wrap justify-center gap-2">
          <Button onClick={toggle} disabled={busy} hotkey="space">
            {paused ? 'Resume' : 'Pause'}
          </Button>
          <Button onClick={() => setDistractionOpen(true)} hotkey="d">
            Distraction
          </Button>
          <Button variant="primary" onClick={() => setFinishOpen(true)} hotkey="f">
            Finish
          </Button>
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Card
          title="Distractions"
          className="sm:col-span-2"
          action={
            session.distractions.length ? (
              <span className="text-xs text-muted">{session.distractions.length}</span>
            ) : null
          }
        >
          {distractions.length === 0 ? (
            <p className="text-sm text-muted">
              None logged.{' '}
              <span className="pointer-coarse:hidden">
                Press <kbd>d</kbd>
              </span>
              <span className="hidden pointer-coarse:inline">Tap Distraction</span> the moment you
              notice one; the timer keeps going.
            </p>
          ) : (
            <ul className="space-y-1 text-sm">
              {distractions.map((d) => {
                const offset = Math.max(
                  0,
                  Math.floor(
                    (new Date(d.at).getTime() - new Date(session.started_at).getTime()) / 1000,
                  ),
                )
                return (
                  <li key={d.id} className="flex items-baseline gap-3">
                    <span className="w-16 shrink-0 tabular-nums text-muted">
                      {clockTime(d.at, true)}
                    </span>
                    <span className="w-14 shrink-0 tabular-nums text-xs text-muted">
                      +{formatClock(offset)}
                    </span>
                    <span className="min-w-0 flex-1 break-words">{d.note}</span>
                  </li>
                )
              })}
            </ul>
          )}
        </Card>
        <Card title="Today so far">
          {today ? (
            <dl className="space-y-1.5 text-sm">
              <Row
                label="Focus"
                value={`${formatMinutes(today.focus_minutes)} / ${formatMinutes(today.target_minutes)}`}
              />
              <Row label="Finished sessions" value={String(today.sessions)} />
              <Row label="Distractions" value={String(today.distractions)} />
              <Row
                label="Avg focus"
                value={
                  today.avg_focus_rating === null ? '—' : `${today.avg_focus_rating.toFixed(1)}/5`
                }
              />
            </dl>
          ) : (
            <p className="text-sm text-muted">…</p>
          )}
          <p className="mt-3 text-xs text-muted">
            Finished sessions only; this one counts when it ends.
          </p>
        </Card>
      </div>

      <DistractionDialog
        open={distractionOpen}
        onClose={() => setDistractionOpen(false)}
        sessionId={session.id}
      />
      <FinishDialog session={session} open={finishOpen} onClose={() => setFinishOpen(false)} />
    </div>
  )
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-2">
      <dt className="text-muted">{label}</dt>
      <dd className="font-medium tabular-nums">{value}</dd>
    </div>
  )
}

/** The intention as text; click (or `e`) turns it into an input. Enter saves, Esc or blur cancels. */
function IntentionEditor({
  value,
  editing,
  saving,
  onStart,
  onStop,
  onSave,
}: {
  value: string
  editing: boolean
  saving: boolean
  onStart: () => void
  onStop: () => void
  onSave: (intention: string) => void
}) {
  if (!editing) {
    return (
      <button
        type="button"
        onClick={onStart}
        className="mt-1 block max-w-full truncate text-left text-xl pointer-coarse:min-h-11 font-semibold hover:text-accent"
        title="Click or press e to edit"
        aria-label={`Edit intention: ${value}`}
      >
        {value}
      </button>
    )
  }
  return <IntentionInput initial={value} saving={saving} onCancel={onStop} onSave={onSave} />
}

function IntentionInput({
  initial,
  saving,
  onCancel,
  onSave,
}: {
  initial: string
  saving: boolean
  onCancel: () => void
  onSave: (intention: string) => void
}) {
  const [text, setText] = useState(initial)
  const submit = (e: FormEvent) => {
    e.preventDefault()
    const trimmed = text.trim()
    if (!trimmed || trimmed === initial) return onCancel()
    onSave(trimmed)
  }
  return (
    <form onSubmit={submit} className="mt-1">
      <Input
        autoFocus
        value={text}
        disabled={saving}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Escape') onCancel()
        }}
        onBlur={() => {
          if (!saving) onCancel()
        }}
        maxLength={300}
        className="text-xl font-semibold"
        aria-label="Intention"
      />
    </form>
  )
}
