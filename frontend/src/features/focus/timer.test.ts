import { describe, expect, it } from 'vitest'
import {
  elapsedSeconds,
  endsAtMs,
  formatTimer,
  phase,
  plannedSeconds,
  presetLabel,
  progress,
  remainingSeconds,
  type SessionTiming,
} from './timer'

const T = (hhmmss: string) => new Date(`2026-10-26T${hhmmss}Z`)

const running: SessionTiming = {
  state: 'running',
  started_at: '2026-10-26T10:00:00Z',
  paused_at: null,
  paused_seconds: 0,
  ended_at: null,
  preset: { kind: 'pomodoro', work_minutes: 25, break_minutes: 5 },
}
const paused: SessionTiming = {
  ...running,
  state: 'paused',
  paused_at: '2026-10-26T10:05:00Z',
  paused_seconds: 60,
}
const free: SessionTiming = {
  ...running,
  preset: { kind: 'free', work_minutes: null, break_minutes: null },
}

describe('elapsedSeconds', () => {
  it('counts wall time while running', () => {
    expect(elapsedSeconds(running, T('10:10:00'))).toBe(600)
  })
  it('subtracts completed pauses', () => {
    expect(elapsedSeconds({ ...running, paused_seconds: 120 }, T('10:10:00'))).toBe(480)
  })
  it('freezes while paused: completed pauses and the open pause both come off', () => {
    // 10 min wall − 1 min earlier pause − 5 min open pause = 4 min
    expect(elapsedSeconds(paused, T('10:10:00'))).toBe(240)
    expect(elapsedSeconds(paused, T('10:20:00'))).toBe(240)
  })
  it('uses ended_at once finished, whatever now is', () => {
    const finished: SessionTiming = {
      ...running,
      state: 'finished',
      ended_at: '2026-10-26T10:30:00Z',
      paused_seconds: 300,
    }
    expect(elapsedSeconds(finished, T('12:00:00'))).toBe(1500)
  })
  it('never goes negative', () => {
    expect(elapsedSeconds(running, T('09:59:00'))).toBe(0)
    expect(elapsedSeconds({ ...running, paused_seconds: 9999 }, T('10:10:00'))).toBe(0)
  })
  it('accepts an epoch-ms now and floors fractional seconds', () => {
    expect(elapsedSeconds(running, Date.parse('2026-10-26T10:00:10.900Z'))).toBe(10)
  })
})

describe('remainingSeconds and phase', () => {
  it('counts down a timed preset', () => {
    expect(plannedSeconds(running)).toBe(1500)
    expect(remainingSeconds(running, T('10:10:00'))).toBe(900)
    expect(phase(running, T('10:10:00'))).toBe('work')
  })
  it('goes negative in overtime and never stops', () => {
    expect(remainingSeconds(running, T('10:30:00'))).toBe(-300)
    expect(phase(running, T('10:30:00'))).toBe('overtime')
    expect(phase(running, T('10:25:00'))).toBe('overtime') // exactly zero is the block's end
  })
  it('is null for a free run', () => {
    expect(plannedSeconds(free)).toBeNull()
    expect(remainingSeconds(free, T('10:10:00'))).toBeNull()
    expect(phase(free, T('10:10:00'))).toBe('free')
  })
  it('treats a timed preset without minutes as open-ended', () => {
    const odd: SessionTiming = {
      ...running,
      preset: { kind: 'deepwork', work_minutes: null, break_minutes: null },
    }
    expect(remainingSeconds(odd, T('10:10:00'))).toBeNull()
    expect(phase(odd, T('10:10:00'))).toBe('free')
  })
  it('holds its value while paused', () => {
    expect(remainingSeconds(paused, T('10:10:00'))).toBe(1260)
    expect(remainingSeconds(paused, T('11:00:00'))).toBe(1260)
  })
})

describe('formatTimer', () => {
  it('counts down during the block', () => {
    expect(formatTimer(running, T('10:10:00'))).toBe('15:00')
    expect(formatTimer(running, T('10:00:00'))).toBe('25:00')
  })
  it('shows overtime with a leading plus', () => {
    expect(formatTimer(running, T('10:25:00'))).toBe('+00:00')
    expect(formatTimer(running, T('10:30:12'))).toBe('+05:12')
  })
  it('counts up on a free run, with hours once past 60 minutes', () => {
    expect(formatTimer(free, T('10:10:00'))).toBe('10:00')
    expect(formatTimer(free, T('11:05:03'))).toBe('1:05:03')
  })
})

describe('progress', () => {
  it('is the fraction of the block done, clamped to 1', () => {
    expect(progress(running, T('10:10:00'))).toBeCloseTo(0.4)
    expect(progress(running, T('10:40:00'))).toBe(1)
  })
  it('is null for a free run', () => {
    expect(progress(free, T('10:10:00'))).toBeNull()
  })
})

describe('endsAtMs', () => {
  it('projects the end of the block from now while running', () => {
    expect(endsAtMs(running, T('10:10:00'))).toBe(T('10:25:00').getTime())
  })
  it('is null while paused or on a free run', () => {
    expect(endsAtMs(paused, T('10:10:00'))).toBeNull()
    expect(endsAtMs(free, T('10:10:00'))).toBeNull()
  })
})

describe('presetLabel', () => {
  it('names the preset with its minutes', () => {
    expect(presetLabel({ kind: 'pomodoro', work_minutes: 25, break_minutes: 5 })).toBe(
      'Pomodoro 25/5',
    )
    expect(presetLabel({ kind: 'deepwork', work_minutes: 50, break_minutes: 10 })).toBe(
      'Deep work 50/10',
    )
    expect(presetLabel({ kind: 'free', work_minutes: null, break_minutes: null })).toBe('Free run')
    expect(presetLabel({ kind: 'deepwork', work_minutes: null, break_minutes: null })).toBe(
      'Deep work',
    )
  })
})
