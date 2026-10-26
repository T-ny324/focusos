/**
 * Pure timer maths. The server owns `started_at`, `paused_at` and `paused_seconds`; the browser
 * only supplies `now` and recomputes — nothing accumulates locally, so a reload or a 30 s refetch
 * can never drift the clock.
 */
import { formatClock } from '@/lib/time'
import type { SessionOut, TimerPreset } from './types'

/** The slice of a session the timer needs (tests pass literals). */
export type SessionTiming = Pick<
  SessionOut,
  'state' | 'started_at' | 'paused_at' | 'paused_seconds' | 'ended_at' | 'preset'
> & { planned_minutes?: number | null }

export type TimerPhase = 'work' | 'overtime' | 'free'

type Instant = Date | number | string

function ms(value: Instant): number {
  return typeof value === 'number' ? value : new Date(value).getTime()
}

/**
 * Planned work length in seconds; null for an open-ended (free) run. A session started from a
 * plan block carries `planned_minutes` (the block's length, or 5 for a smallest-next-action
 * block) and that wins over the preset's work minutes.
 */
export function plannedSeconds(
  session: Pick<SessionTiming, 'preset' | 'planned_minutes'>,
): number | null {
  if (session.planned_minutes != null && session.planned_minutes > 0) {
    return session.planned_minutes * 60
  }
  const { kind, work_minutes } = session.preset
  if (kind === 'free' || work_minutes === null) return null
  return work_minutes * 60
}

/**
 * Focused seconds so far: (now − started_at) − paused_seconds − (now − paused_at while paused).
 * A finished session uses `ended_at` instead of `now`. Whole seconds, never negative.
 */
export function elapsedSeconds(session: SessionTiming, now: Instant): number {
  const end = session.ended_at ? ms(session.ended_at) : ms(now)
  let seconds = (end - ms(session.started_at)) / 1000 - session.paused_seconds
  if (session.state === 'paused' && session.paused_at) {
    seconds -= Math.max(0, (end - ms(session.paused_at)) / 1000)
  }
  return Math.max(0, Math.floor(seconds))
}

/** Seconds left of the work block — negative once in overtime; null for a free run. */
export function remainingSeconds(session: SessionTiming, now: Instant): number | null {
  const planned = plannedSeconds(session)
  return planned === null ? null : planned - elapsedSeconds(session, now)
}

/** 'work' while the block has time left, 'overtime' from the moment it hits zero, 'free' for a free run. */
export function phase(session: SessionTiming, now: Instant): TimerPhase {
  const remaining = remainingSeconds(session, now)
  if (remaining === null) return 'free'
  return remaining > 0 ? 'work' : 'overtime'
}

/** Fraction of the work block done, clamped to [0, 1]; null for a free run. */
export function progress(session: SessionTiming, now: Instant): number | null {
  const planned = plannedSeconds(session)
  if (planned === null) return null
  return Math.min(1, elapsedSeconds(session, now) / planned)
}

/** "24:59" counting down, "+01:30" past the planned block, "12:05" counting up on a free run. */
export function formatTimer(session: SessionTiming, now: Instant): string {
  const remaining = remainingSeconds(session, now)
  if (remaining === null) return formatClock(elapsedSeconds(session, now))
  if (remaining > 0) return formatClock(remaining)
  return `+${formatClock(-remaining)}`
}

/** When the work block ends if the session keeps running (ms epoch); null when paused or free. */
export function endsAtMs(session: SessionTiming, now: Instant): number | null {
  if (session.state !== 'running') return null
  const remaining = remainingSeconds(session, now)
  return remaining === null ? null : ms(now) + remaining * 1000
}

/** "Pomodoro 25/5", "Deep work 50/10", "Free run". */
export function presetLabel(preset: TimerPreset): string {
  if (preset.kind === 'free') return 'Free run'
  const name = preset.kind === 'pomodoro' ? 'Pomodoro' : 'Deep work'
  if (preset.work_minutes === null) return name
  return `${name} ${preset.work_minutes}/${preset.break_minutes ?? 0}`
}
