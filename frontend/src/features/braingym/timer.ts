/** Pure speedcube-timer state machine: idle → holding → ready → running → stopped. */

export const HOLD_MS = 300

export type TimerPhase = 'idle' | 'holding' | 'ready' | 'running' | 'stopped'

export interface TimerState {
  phase: TimerPhase
  /** When the key went down (holding/ready). */
  holdStartedAt: number | null
  /** When the timer started running. */
  startedAt: number | null
  /** Final time once stopped, else 0. */
  elapsedMs: number
}

export type TimerAction =
  | { type: 'keydown'; at: number }
  | { type: 'keyup'; at: number }
  | { type: 'tick'; at: number }
  | { type: 'reset' }

export const initialTimer: TimerState = {
  phase: 'idle',
  holdStartedAt: null,
  startedAt: null,
  elapsedMs: 0,
}

export function reduceTimer(state: TimerState, action: TimerAction): TimerState {
  switch (action.type) {
    case 'reset':
      return initialTimer
    case 'keydown':
      if (state.phase === 'idle' || state.phase === 'stopped') {
        return { phase: 'holding', holdStartedAt: action.at, startedAt: null, elapsedMs: 0 }
      }
      if (state.phase === 'running' && state.startedAt !== null) {
        return {
          ...state,
          phase: 'stopped',
          holdStartedAt: null,
          elapsedMs: Math.max(0, action.at - state.startedAt),
        }
      }
      return state
    case 'tick':
      if (
        state.phase === 'holding' &&
        state.holdStartedAt !== null &&
        action.at - state.holdStartedAt >= HOLD_MS
      ) {
        return { ...state, phase: 'ready' }
      }
      return state
    case 'keyup': {
      if (state.phase === 'ready') {
        return { phase: 'running', holdStartedAt: null, startedAt: action.at, elapsedMs: 0 }
      }
      if (state.phase === 'holding') {
        // A release after the threshold counts as ready even if no tick fired in between.
        if (state.holdStartedAt !== null && action.at - state.holdStartedAt >= HOLD_MS) {
          return { phase: 'running', holdStartedAt: null, startedAt: action.at, elapsedMs: 0 }
        }
        return initialTimer
      }
      return state
    }
  }
}

/** Milliseconds to show on the clock at time `now`. */
export function elapsedAt(state: TimerState, now: number): number {
  if (state.phase === 'running' && state.startedAt !== null) {
    return Math.max(0, now - state.startedAt)
  }
  return state.phase === 'stopped' ? state.elapsedMs : 0
}
