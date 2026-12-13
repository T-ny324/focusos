import { useCallback, useEffect, useRef, useState, type PointerEvent } from 'react'
import { Button, Kbd, useToast } from '@/components/ui'
import { useHotkey } from '@/lib/hotkeys'
import {
  DEFAULT_EVENT,
  useDeleteSolve,
  useLogSolve,
  useSetPenalty,
  useSolveStats,
  useSolves,
} from './api'
import { formatMs, formatSolve, formatStat, meanSummary, penaltyLabel } from './format'
import { generateScramble } from './scramble'
import { elapsedAt, initialTimer, reduceTimer, type TimerAction, type TimerState } from './timer'
import type { CubePenalty, SolveOut } from './types'

const GROUP = 'Brain gym'

const PHASE_COLOR: Record<TimerState['phase'], string> = {
  idle: 'text-fg',
  holding: 'text-bad',
  ready: 'text-ok',
  running: 'text-fg',
  stopped: 'text-fg',
}

/** Speedcube timer. `active` is false while a dialog is open so space and friends are not stolen. */
export function CubeTimer({ active }: { active: boolean }) {
  const { toast } = useToast()
  const solves = useSolves(DEFAULT_EVENT, 12)
  const stats = useSolveStats(DEFAULT_EVENT)
  const logSolve = useLogSolve()
  const deleteSolve = useDeleteSolve()
  const setPenaltyMutation = useSetPenalty()
  // The solve returned by the last successful log (or penalty change). 2 / x act on THIS, never on
  // solves[0], which can be stale while the post-log refetch is still in flight.
  const [lastLogged, setLastLogged] = useState<SolveOut | null>(null)

  const [timer, setTimer] = useState<TimerState>(initialTimer)
  const timerRef = useRef<TimerState>(initialTimer)
  /** The touch-pad finger currently holding the timer (see padDown), or null. */
  const holdingPointer = useRef<number | null>(null)
  const [now, setNow] = useState(() => performance.now())
  const [scramble, setScramble] = useState(() => generateScramble())
  const scrambleRef = useRef(scramble)
  useEffect(() => {
    scrambleRef.current = scramble
  }, [scramble])

  const send = useCallback((action: TimerAction): { prev: TimerState; next: TimerState } => {
    const prev = timerRef.current
    const next = reduceTimer(prev, action)
    timerRef.current = next
    setTimer(next)
    return { prev, next }
  }, [])

  const last: SolveOut | undefined = lastLogged ?? solves.data?.[0]

  // Clock tick: drives the hold → ready transition and the live display.
  const ticking = timer.phase === 'holding' || timer.phase === 'ready' || timer.phase === 'running'
  useEffect(() => {
    if (!ticking) return
    const id = setInterval(() => {
      const at = performance.now()
      setNow(at)
      send({ type: 'tick', at })
    }, 30)
    return () => clearInterval(id)
  }, [ticking, send])

  const stopAndLog = useCallback(
    (at: number) => {
      const { prev, next } = send({ type: 'keydown', at })
      if (prev.phase === 'running' && next.phase === 'stopped') {
        logSolve.mutate(
          {
            time_ms: Math.round(next.elapsedMs),
            penalty: 'none',
            scramble: scrambleRef.current,
            event: DEFAULT_EVENT,
          },
          { onSuccess: (solve) => setLastLogged(solve) },
        )
        setScramble(generateScramble())
      }
    },
    [send, logSolve],
  )

  // While running, ANY key stops the timer (captured before the hotkey registry sees it).
  // While active, space keyup releases the hold.
  useEffect(() => {
    if (!active) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (timerRef.current.phase !== 'running') return
      if (['Shift', 'Meta', 'Control', 'Alt'].includes(e.key)) return
      e.preventDefault()
      e.stopImmediatePropagation()
      if (!e.repeat) stopAndLog(performance.now())
    }
    const onKeyUp = (e: KeyboardEvent) => {
      if (e.key !== ' ') return
      // A finger on the touch pad owns this hold; its release starts the timer, not the key's.
      if (holdingPointer.current !== null) return
      const phase = timerRef.current.phase
      if (phase === 'holding' || phase === 'ready') {
        e.preventDefault()
        send({ type: 'keyup', at: performance.now() })
      }
    }
    // The keyup never arrives if the window loses focus mid-hold: go back to idle.
    const onBlur = () => {
      const phase = timerRef.current.phase
      if (phase === 'holding' || phase === 'ready') send({ type: 'reset' })
    }
    window.addEventListener('keydown', onKeyDown, true)
    window.addEventListener('keyup', onKeyUp)
    window.addEventListener('blur', onBlur)
    return () => {
      window.removeEventListener('keydown', onKeyDown, true)
      window.removeEventListener('keyup', onKeyUp)
      window.removeEventListener('blur', onBlur)
    }
  }, [active, send, stopAndLog])

  // Leaving the page/dialog mid-hold must not leave the timer stuck.
  useEffect(() => {
    if (!active && (timerRef.current.phase === 'holding' || timerRef.current.phase === 'ready')) {
      send({ type: 'reset' })
    }
  }, [active, send])

  const settled = timer.phase === 'idle' || timer.phase === 'stopped'

  useHotkey(
    'space',
    () => {
      const phase = timerRef.current.phase
      if (phase === 'idle' || phase === 'stopped') send({ type: 'keydown', at: performance.now() })
    },
    'Cube timer: hold ≥ 0.3 s, release to start, any key to stop',
    { group: GROUP, whileTyping: false, enabled: active },
  )

  /** Toggle a penalty on the last logged solve via PATCH (same penalty again clears it). */
  function setPenalty(target: CubePenalty) {
    if (!last || setPenaltyMutation.isPending || !settled) return
    const penalty: CubePenalty = last.penalty === target ? 'none' : target
    setPenaltyMutation.mutate(
      { id: last.id, penalty },
      {
        onSuccess: (solve) => {
          setLastLogged(solve)
          toast(
            penalty === 'none' ? 'Penalty removed' : penalty === 'dnf' ? 'Marked DNF' : 'Marked +2',
            'ok',
          )
        },
      },
    )
  }

  function confirmDelete(solve: SolveOut) {
    if (!window.confirm(`Delete the solve ${formatSolve(solve.time_ms, solve.penalty)}?`)) return
    deleteSolve.mutate(solve.id, {
      onSuccess: () => setLastLogged((l) => (l?.id === solve.id ? null : l)),
    })
  }

  // Touch pad: same state machine as space. Press = keydown (arms), release = keyup (starts),
  // press while running = stop. The release that follows a stop is ignored by the reducer.
  function padDown(e: PointerEvent<HTMLDivElement>) {
    if (!active || e.button > 0) return
    e.preventDefault()
    const phase = timerRef.current.phase
    if (phase === 'running') {
      stopAndLog(performance.now())
    } else if (phase === 'idle' || phase === 'stopped') {
      holdingPointer.current = e.pointerId
      e.currentTarget.setPointerCapture(e.pointerId)
      send({ type: 'keydown', at: performance.now() })
    }
  }
  function padUp(e: PointerEvent<HTMLDivElement>) {
    if (holdingPointer.current !== e.pointerId) return
    holdingPointer.current = null
    const phase = timerRef.current.phase
    if (phase === 'holding' || phase === 'ready') send({ type: 'keyup', at: performance.now() })
  }
  function padCancel(e: PointerEvent<HTMLDivElement>) {
    if (holdingPointer.current !== e.pointerId) return
    holdingPointer.current = null
    const phase = timerRef.current.phase
    if (phase === 'holding' || phase === 'ready') send({ type: 'reset' })
  }

  const idleKeys = active && settled
  useHotkey('2', () => setPenalty('+2'), 'Cube: toggle +2 on the last solve', {
    group: GROUP,
    enabled: idleKeys,
  })
  useHotkey('x', () => setPenalty('dnf'), 'Cube: toggle DNF on the last solve', {
    group: GROUP,
    enabled: idleKeys,
  })
  useHotkey('n', () => setScramble(generateScramble()), 'Cube: new scramble', {
    group: GROUP,
    enabled: idleKeys,
  })
  useHotkey(
    'backspace',
    () => {
      if (last) confirmDelete(last)
    },
    'Cube: delete the last solve (asks first)',
    { group: GROUP, enabled: idleKeys },
  )

  let display: string
  if (timer.phase === 'running') display = formatMs(elapsedAt(timer, now))
  else if (timer.phase === 'stopped') display = formatMs(timer.elapsedMs)
  else if (timer.phase === 'holding' || timer.phase === 'ready') display = '0.00'
  else display = last ? formatSolve(last.time_ms, last.penalty) : '0.00'

  const hint =
    timer.phase === 'holding'
      ? 'keep holding…'
      : timer.phase === 'ready'
        ? 'release to start'
        : timer.phase === 'running'
          ? 'any key to stop'
          : 'hold space'
  const padHint =
    timer.phase === 'holding'
      ? 'keep holding…'
      : timer.phase === 'ready'
        ? 'release to start'
        : timer.phase === 'running'
          ? 'tap to stop'
          : 'hold, then release to start'
  const padTone =
    timer.phase === 'holding'
      ? 'border-bad text-bad'
      : timer.phase === 'ready'
        ? 'border-ok text-ok'
        : 'border-border text-muted'

  const s = stats.data
  const statCells: [string, string][] = [
    ['ao5', formatStat(s?.ao5_ms ?? null)],
    ['ao12', formatStat(s?.ao12_ms ?? null)],
    ['ao100', formatStat(s?.ao100_ms ?? null)],
    ['best', formatStat(s?.best_ms ?? null)],
    ['today', s ? String(s.today_count) : '—'],
  ]

  return (
    <div className="space-y-4">
      <div className="flex items-start justify-between gap-3">
        <p className="font-mono text-sm leading-relaxed text-muted" aria-label="Scramble">
          {scramble}
        </p>
        <span className="shrink-0 text-xs text-muted pointer-coarse:hidden">
          <Kbd>n</Kbd> new
        </span>
      </div>

      <div className="py-6 text-center">
        <div
          className={`font-mono text-6xl sm:text-7xl font-semibold tabular-nums ${PHASE_COLOR[timer.phase]}`}
          aria-live="off"
        >
          {display}
        </div>
        <div className="mt-2 text-xs text-muted pointer-coarse:hidden">
          {hint}
          {settled ? (
            <>
              {' · '}
              <Kbd>2</Kbd> +2 · <Kbd>x</Kbd> DNF · <Kbd>⌫</Kbd> delete
            </>
          ) : null}
        </div>
      </div>

      <div className="hidden space-y-2 any-pointer-coarse:block">
        <div
          role="button"
          tabIndex={-1}
          aria-label="Timer pad: hold, release to start, tap to stop"
          onPointerDown={padDown}
          onPointerUp={padUp}
          onPointerCancel={padCancel}
          onContextMenu={(e) => e.preventDefault()}
          className={`flex h-44 select-none items-center justify-center rounded-xl border-2 bg-panel-2 text-sm font-medium [-webkit-touch-callout:none] [touch-action:none] ${padTone}`}
        >
          {padHint}
        </div>
        <div className="grid grid-cols-4 gap-2">
          <Button
            disabled={!last || !settled}
            variant={last?.penalty === '+2' ? 'primary' : 'ghost'}
            onClick={() => setPenalty('+2')}
          >
            +2
          </Button>
          <Button
            disabled={!last || !settled}
            variant={last?.penalty === 'dnf' ? 'primary' : 'ghost'}
            onClick={() => setPenalty('dnf')}
          >
            DNF
          </Button>
          <Button disabled={!settled} onClick={() => setScramble(generateScramble())}>
            Scramble
          </Button>
          <Button
            variant="danger"
            disabled={!last || !settled}
            onClick={() => {
              if (last) confirmDelete(last)
            }}
          >
            Delete
          </Button>
        </div>
      </div>

      <p className="text-center font-mono text-xs text-muted" aria-label="Mean and solve count">
        {meanSummary(s?.mean_ms ?? null, s?.count, s?.dnf_count)}
      </p>

      <dl className="grid grid-cols-3 gap-2 sm:grid-cols-5">
        {statCells.map(([label, value]) => (
          <div key={label} className="rounded-md bg-panel-2 px-2 py-1.5 text-center">
            <dt className="text-[11px] uppercase tracking-wider text-muted">{label}</dt>
            <dd className="font-mono text-sm tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>

      <div>
        <h3 className="mb-1 text-xs font-medium text-muted">Last 12 solves</h3>
        {solves.data && solves.data.length === 0 ? (
          <p className="text-sm text-muted">
            No solves yet. <span className="pointer-coarse:hidden">Hold space to start.</span>
          </p>
        ) : (
          <ul className="divide-y divide-border">
            {(solves.data ?? []).map((sv, i) => (
              <li key={sv.id} className="flex items-center gap-3 py-1 text-sm">
                <span className="w-6 text-right text-xs text-muted tabular-nums">{i + 1}</span>
                <span className="font-mono tabular-nums">
                  {formatSolve(sv.time_ms, sv.penalty)}
                </span>
                {sv.penalty !== 'none' ? (
                  <span className="text-xs text-warn">{penaltyLabel(sv.penalty)}</span>
                ) : null}
                <button
                  type="button"
                  aria-label="Delete solve"
                  onClick={() => confirmDelete(sv)}
                  className="ml-auto px-1 text-muted hover:text-bad pointer-coarse:min-h-11 pointer-coarse:min-w-11 pointer-coarse:text-lg"
                >
                  ×
                </button>
              </li>
            ))}
          </ul>
        )}
        <p className="mt-2 text-xs text-muted">+2 / DNF toggle on the last solve you logged.</p>
      </div>
    </div>
  )
}
