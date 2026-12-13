import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, MathText } from '@/components/ui'
import { SessionBanner, useCurrentSession } from '@/features/focus'
import { TrackBadge, useTracks } from '@/features/tracks'
import { formatMinutes } from '@/lib/time'
import { useUpdateBlock } from './api'
import { notesHaveMore, notesPreview } from './day'
import { hhmm } from './plan'
import { SkipDialog } from './SkipDialog'
import { useStartNext } from './useStartNext'

function startsIn(minutes: number | null, overdue: boolean): string | null {
  if (minutes === null) return null
  if (overdue) return `${formatMinutes(Math.abs(minutes))} late`
  return minutes === 0 ? 'starts now' : `starts in ${formatMinutes(minutes)}`
}

/**
 * The phone's "Now": the running session (timer, pause, open) or the next planned block with big
 * Start / Done / Skip buttons, so starting the next block is one tap from opening the app.
 */
export function NowCard() {
  const session = useCurrentSession()
  const tracks = useTracks()
  const { block, startsInMinutes, isOverdue, disabledReason, pending, start } = useStartNext()
  const update = useUpdateBlock()
  const [skipping, setSkipping] = useState(false)
  const [showNotes, setShowNotes] = useState(false)
  // Done credits the block without a focus session, so it takes a second tap (within 3 s): a
  // slip just below Start must not mark work as done.
  const [confirmDone, setConfirmDone] = useState(false)
  useEffect(() => {
    if (!confirmDone) return
    const t = setTimeout(() => setConfirmDone(false), 3000)
    return () => clearTimeout(t)
  }, [confirmDone])

  // Until we know whether a session is running, offer nothing (Start would 409).
  if (session.isPending) {
    return <section aria-label="Now" className="h-40 rounded-xl border border-border bg-panel" />
  }

  if (session.data) {
    return (
      <section aria-label="Now" className="space-y-1">
        <h2 className="px-1 text-xs font-semibold uppercase tracking-wider text-muted">Now</h2>
        <SessionBanner />
      </section>
    )
  }

  if (!block) {
    return (
      <section
        aria-label="Now"
        className="rounded-xl border border-border bg-panel p-4 text-sm text-muted"
      >
        <p>{disabledReason ?? 'Nothing left planned today.'}</p>
        {disabledReason === 'No plan for today' ? (
          <Link to="/planner" className="mt-2 inline-block min-h-11 leading-[2.75rem] text-accent">
            Plan the day →
          </Link>
        ) : null}
      </section>
    )
  }

  const when = startsIn(startsInMinutes, isOverdue)
  const preview = notesPreview(block.notes)
  const more = notesHaveMore(block.notes)
  return (
    <section aria-label="Now" className="rounded-xl border border-accent/40 bg-panel p-4">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
        <span className="font-mono text-fg">
          {hhmm(block.start_time)}–{hhmm(block.end_time)}
        </span>
        {when ? <span className={isOverdue ? 'text-warn' : ''}>{when}</span> : null}
        {block.track_key ? <TrackBadge trackKey={block.track_key} tracks={tracks.data} /> : null}
      </div>
      <p className="mt-2 text-lg leading-snug font-semibold break-words">{block.action}</p>
      {preview ? (
        <button
          type="button"
          onClick={() => setShowNotes((s) => !s)}
          className="mt-1 block w-full text-left text-sm text-muted"
        >
          <MathText text={showNotes || !more ? (block.notes ?? '') : preview} />
          {more ? <span className="text-accent"> {showNotes ? 'less' : 'more'}</span> : null}
        </button>
      ) : null}
      <Button
        variant="primary"
        className="mt-4 min-h-14 w-full text-base"
        disabled={disabledReason !== null || pending}
        onClick={start}
      >
        {pending ? 'Starting…' : 'Start'}
      </Button>
      {disabledReason ? <p className="mt-1.5 text-xs text-muted">{disabledReason}</p> : null}
      <div className="mt-2 grid grid-cols-2 gap-2">
        <Button
          disabled={update.isPending}
          className={confirmDone ? 'border-ok text-ok' : ''}
          onClick={() => {
            if (!confirmDone) {
              setConfirmDone(true)
              return
            }
            setConfirmDone(false)
            update.mutate({ id: block.id, body: { status: 'done' } })
          }}
        >
          {confirmDone ? 'Tap again: done' : 'Done'}
        </Button>
        <Button disabled={update.isPending} onClick={() => setSkipping(true)}>
          Skip
        </Button>
      </div>
      <SkipDialog block={block} open={skipping} onClose={() => setSkipping(false)} />
    </section>
  )
}
