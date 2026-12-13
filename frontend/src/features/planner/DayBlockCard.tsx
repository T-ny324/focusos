import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, MathText } from '@/components/ui'
import { TrackBadge } from '@/features/tracks'
import type { Track } from '@/features/tracks'
import {
  canDone,
  canMove,
  canPartial,
  canSkip,
  canStart,
  canUndo,
  isMuted,
  itemsLabel,
  kindTag,
  minutesLabel,
  notesHaveMore,
  notesPreview,
  sessionsLabel,
  topicChip,
} from './day'
import { hhmm } from './plan'
import { StatusPill } from './StatusPill'
import type { DayBlockOut, UpdatableStatus } from './types'

const TAG =
  'shrink-0 rounded border border-border px-1 text-[10px] uppercase tracking-wide text-muted'
const ACTION = 'px-2 py-0.5 text-xs'

export interface DayBlockActions {
  sessionOpen: boolean
  busy: boolean
  onStart: (b: DayBlockOut) => void
  onStatus: (b: DayBlockOut, status: UpdatableStatus) => void
  onSkip: (b: DayBlockOut) => void
  onMoveTomorrow: (b: DayBlockOut) => void
}

/** One block of the day timeline. Actions are plain buttons (keyboard reachable via Tab). */
export function DayBlockCard({
  block: b,
  tracks,
  isCurrent,
  actions,
}: {
  block: DayBlockOut
  tracks: Track[] | undefined
  isCurrent: boolean
  actions: DayBlockActions
}) {
  const [open, setOpen] = useState(false)
  const preview = notesPreview(b.notes)
  const hasMore = notesHaveMore(b.notes)
  const items = itemsLabel(b.items)
  const sessions = sessionsLabel(b.tutor_sessions.length)
  const kind = kindTag(b.kind)
  const expandable = hasMore || b.items.length > 0
  const { sessionOpen, busy } = actions

  return (
    <li
      className={`py-2 ${isMuted(b) ? 'opacity-60' : ''} ${isCurrent ? 'border-l-2 border-accent pl-2' : ''}`}
    >
      <div className="flex flex-wrap items-start gap-x-3 gap-y-1 sm:flex-nowrap">
        <span className="order-1 w-24 shrink-0 pt-0.5 font-mono text-xs text-muted">
          {hhmm(b.start_time)}–{hhmm(b.end_time)}
        </span>
        <div className="order-4 min-w-0 basis-full sm:order-2 sm:basis-0 sm:flex-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            {isCurrent ? (
              <span className="shrink-0 text-[10px] font-semibold uppercase tracking-wide text-accent">
                now
              </span>
            ) : null}
            <span className={`min-w-0 text-sm ${b.status === 'moved' ? 'text-muted' : ''}`}>
              {b.action}
            </span>
            {kind ? <span className={TAG}>{kind}</span> : null}
            {b.learning_track ? <span className={TAG}>{b.learning_track}</span> : null}
            {b.track_key ? (
              <TrackBadge
                trackKey={b.track_key}
                tracks={tracks}
                className="order-3 shrink-0 sm:order-4"
              />
            ) : null}
            {b.optional ? <span className={`${TAG} italic`}>optional</span> : null}
            {b.priority === 1 ? (
              <span className="shrink-0 text-[10px] font-semibold uppercase text-warn">must</span>
            ) : null}
          </div>
          {preview && !open ? (
            <p className="mt-0.5 truncate text-xs text-muted">{preview}</p>
          ) : null}
          {open && b.notes ? <MathText text={b.notes} className="mt-1 text-xs text-muted" /> : null}
          {b.topics.length > 0 || items || sessions ? (
            <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-muted">
              {b.topics.map((t) => (
                <span
                  key={t.topic_id}
                  title={t.archived ? 'archived' : t.label}
                  className={`rounded-full border border-border px-1.5 py-0.5 ${t.archived ? 'opacity-60' : ''}`}
                >
                  {topicChip(t)}
                </span>
              ))}
              {items ? <span>{items}</span> : null}
              {sessions ? <span>{sessions}</span> : null}
            </div>
          ) : null}
          {open && b.items.length > 0 ? (
            <ul className="mt-1 space-y-0.5 text-xs">
              {b.items.map((it) => (
                <li key={it.attempt_id} className={`flex gap-2 ${it.due ? '' : 'text-muted'}`}>
                  <span className="w-3 shrink-0 text-ok">{it.covered ? '✓' : ''}</span>
                  <span className="shrink-0 text-muted">{it.track}</span>
                  <span className="min-w-0 truncate">
                    {it.topic} · {it.item}
                  </span>
                  <span className="ml-auto shrink-0 font-mono text-muted">{it.next_due}</span>
                </li>
              ))}
            </ul>
          ) : null}
          {b.status === 'moved' || b.status === 'skipped' || b.status === 'partial' ? (
            b.status_note ? (
              <p className="mt-0.5 text-xs text-muted">{b.status_note}</p>
            ) : null
          ) : null}
          {b.after_hard_stop ? <p className="mt-0.5 text-xs text-muted">after hard stop</p> : null}
          {b.outside_window ? (
            <p className="mt-0.5 text-xs text-muted">before the work window</p>
          ) : null}
        </div>
        <span className="order-2 ml-auto w-16 shrink-0 pt-0.5 text-right sm:order-3 sm:ml-0 font-mono text-xs text-muted">
          {minutesLabel(b)}
        </span>
        <StatusPill
          status={b.status}
          skipReason={b.skip_reason}
          className="order-3 shrink-0 sm:order-4"
        />
      </div>
      <div className="mt-1 flex flex-wrap items-center justify-end gap-1.5">
        {expandable ? (
          <Button
            variant="ghost"
            className={`${ACTION} mr-auto`}
            aria-expanded={open}
            onClick={() => setOpen((v) => !v)}
          >
            {open ? 'Less' : 'More'}
          </Button>
        ) : null}
        {b.status === 'active' ? <span className="text-xs text-accent">in progress</span> : null}
        {canStart(b) && b.status === 'planned' ? (
          <Button
            variant="ghost"
            className={ACTION}
            disabled={sessionOpen || busy}
            title={sessionOpen ? 'A session is already running' : undefined}
            onClick={() => actions.onStart(b)}
          >
            Start
          </Button>
        ) : null}
        {canDone(b) ? (
          <Button
            variant="ghost"
            className={ACTION}
            disabled={busy}
            onClick={() => actions.onStatus(b, 'done')}
          >
            Done
          </Button>
        ) : null}
        {canPartial(b) ? (
          <Button
            variant="ghost"
            className={ACTION}
            disabled={busy}
            onClick={() => actions.onStatus(b, 'partial')}
          >
            Partial
          </Button>
        ) : null}
        {canSkip(b) ? (
          <Button variant="ghost" className={ACTION} onClick={() => actions.onSkip(b)}>
            Skip
          </Button>
        ) : null}
        {canMove(b) && b.status === 'planned' ? (
          <Button
            variant="ghost"
            className={ACTION}
            disabled={busy}
            title="Move to tomorrow"
            onClick={() => actions.onMoveTomorrow(b)}
          >
            Move → tomorrow
          </Button>
        ) : null}
        {canMove(b) && b.status === 'planned' ? (
          <Link
            to="/planner"
            className="rounded-md border border-border px-2 py-0.5 text-xs hover:bg-panel-2 pointer-coarse:inline-flex pointer-coarse:min-h-11 pointer-coarse:items-center pointer-coarse:px-3"
          >
            Edit
          </Link>
        ) : null}
        {canUndo(b) ? (
          <Button
            variant="ghost"
            className={ACTION}
            disabled={busy}
            onClick={() => actions.onStatus(b, 'planned')}
          >
            Undo
          </Button>
        ) : null}
      </div>
    </li>
  )
}
