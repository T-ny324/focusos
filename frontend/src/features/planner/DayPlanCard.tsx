import { Fragment, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Button, Card, Input, MathText, useToast } from '@/components/ui'
import { useCurrentSession } from '@/features/focus'
import { useHealth } from '@/features/settings'
import { useTracks } from '@/features/tracks'
import { formatDayKey, todayKey } from '@/lib/time'
import { useCarryOver, useDayView, useMoveBlock, useStartBlock, useUpdateBlock } from './api'
import { CoveragePanel } from './CoveragePanel'
import { DayBlockCard } from './DayBlockCard'
import {
  carryOverSummary,
  carryOverTarget,
  carryableBlocks,
  lateSuggestion,
  lateSuggestionText,
  nowMarkerIndex,
  sourceTag,
  tomorrowKey,
  totalsLine,
  windowLine,
} from './day'
import { usePlannerHotkey } from './hotkeys'
import { shiftDayKey } from './plan'
import { SkipDialog } from './SkipDialog'
import type { DayBlockOut, UpdatableStatus } from './types'
import { useNowHHMM } from './useNow'

const GROUP = 'Today'
const NAV = 'px-2 py-0.5 text-xs'

/** The Today view's plan: date navigation, timeline, coverage, deferred notes, carry-over. */
export function DayPlanCard() {
  const health = useHealth()
  const today = health.data?.day_key ?? todayKey()
  // `/today?day=YYYY-MM-DD` (or the old `/?day=…`) opens the card on that day (deep link from the planner or a chat).
  const [params] = useSearchParams()
  const [picked, setPicked] = useState<string | null>(() => {
    const fromUrl = params.get('day')
    return fromUrl && /^\d{4}-\d{2}-\d{2}$/.test(fromUrl) ? fromUrl : null
  })
  const dayKey = picked ?? today
  const isServerToday = dayKey === today
  const view = useDayView(dayKey)
  // Next-morning flow: when looking at today, yesterday's leftovers get a one-tap carry-over.
  const yesterday = useDayView(shiftDayKey(today, -1), isServerToday)
  const tracks = useTracks(true)
  const session = useCurrentSession()
  const now = useNowHHMM()
  const navigate = useNavigate()
  const { toast } = useToast()
  const start = useStartBlock()
  const update = useUpdateBlock()
  const move = useMoveBlock()
  const carry = useCarryOver()
  const [skipping, setSkipping] = useState<DayBlockOut | null>(null)

  usePlannerHotkey('left', () => setPicked(shiftDayKey(dayKey, -1)), 'Previous day', {
    group: GROUP,
  })
  usePlannerHotkey('right', () => setPicked(shiftDayKey(dayKey, 1)), 'Next day', { group: GROUP })
  usePlannerHotkey('t', () => setPicked(null), 'Jump to today', { group: GROUP })

  const busy = start.isPending || update.isPending || move.isPending || carry.isPending

  const setStatus = (b: DayBlockOut, status: UpdatableStatus) =>
    update.mutate({ id: b.id, body: { status } })
  const startBlock = (b: DayBlockOut) =>
    start.mutate(b.id, {
      onSuccess: (started) => {
        toast(`Started: ${started.action}`, 'ok')
        navigate('/focus')
      },
    })
  const moveTomorrow = (b: DayBlockOut) => {
    const to = tomorrowKey(dayKey)
    move.mutate(
      { id: b.id, body: { to_day_key: to } },
      {
        onSuccess: (r) =>
          toast(
            `Moved to ${formatDayKey(to)} · ${r.moved_to.start_time.slice(0, 5)}–${r.moved_to.end_time.slice(0, 5)}`,
            'ok',
          ),
      },
    )
  }
  const addItem = (block: DayBlockOut, attemptId: number) =>
    update.mutate(
      { id: block.id, body: { attempt_ids: [...block.attempt_ids, attemptId] } },
      { onSuccess: () => toast(`Added to ${block.action}`, 'ok') },
    )
  const carryOver = (from: string, to: string) =>
    carry.mutate(
      { from_day_key: from, to_day_key: to },
      {
        onSuccess: (r) =>
          toast(carryOverSummary(r.moved.length, r.unmoved.length, formatDayKey(to)), 'ok'),
      },
    )
  const leftoverYesterday =
    isServerToday && yesterday.data ? carryableBlocks(yesterday.data.blocks) : 0

  const header = (
    <div className="flex flex-wrap items-center gap-1.5 normal-case tracking-normal">
      <Button
        className={NAV}
        aria-label="Previous day"
        title="Previous day (←)"
        onClick={() => setPicked(shiftDayKey(dayKey, -1))}
      >
        ◀
      </Button>
      <span className="text-sm font-semibold text-fg">{formatDayKey(dayKey)}</span>
      <Button
        className={NAV}
        aria-label="Next day"
        title="Next day (→)"
        onClick={() => setPicked(shiftDayKey(dayKey, 1))}
      >
        ▶
      </Button>
      {isServerToday ? (
        <span className="rounded border border-accent/50 px-1 text-[10px] uppercase text-accent">
          today
        </span>
      ) : (
        <Button className={NAV} title="Jump to today (t)" onClick={() => setPicked(null)}>
          Today
        </Button>
      )}
      <Input
        type="date"
        className="w-36 py-0.5 text-xs pointer-coarse:py-2"
        aria-label="Pick a day"
        value={dayKey}
        onChange={(e) =>
          setPicked(e.target.value && e.target.value !== today ? e.target.value : null)
        }
      />
    </div>
  )
  const edit = (
    <Link
      to="/planner"
      className="shrink-0 whitespace-nowrap text-xs text-accent hover:underline pointer-coarse:py-3 pointer-coarse:pl-2"
    >
      Edit plan<span className="pointer-coarse:hidden"> · g p</span>
    </Link>
  )

  const body = () => {
    if (view.isLoading) return <p className="text-sm text-muted">Loading the plan…</p>
    if (view.isError || !view.data)
      return <p className="text-sm text-bad">Could not load the plan.</p>
    const v = view.data
    const clock = v.is_today ? now : null

    if (!v.exists) {
      return (
        <div className="space-y-1 text-sm">
          <p className="text-muted">No plan for {formatDayKey(dayKey)}.</p>
          <Link to="/planner" className="text-accent hover:underline">
            Plan the day →
          </Link>
          {v.coverage.due_items_total > 0 ? (
            <p className="text-xs text-muted">{v.coverage.due_items_total} review items due</p>
          ) : null}
        </div>
      )
    }

    const marker = clock ? nowMarkerIndex(v.blocks, clock) : -2
    const late = clock ? lateSuggestion(v, clock) : null
    const carryTo = carryOverTarget(v, today, now)
    const tag = sourceTag(v.source)
    const actions = {
      sessionOpen: Boolean(session.data),
      busy,
      onStart: startBlock,
      onStatus: setStatus,
      onSkip: setSkipping,
      onMoveTomorrow: moveTomorrow,
    }
    const nowRow = (
      <li
        aria-label="Current time"
        className="flex items-center gap-2 py-1 text-[11px] text-accent"
      >
        <span className="h-px flex-1 bg-accent/40" />
        <span className="font-mono">now {clock}</span>
        <span className="h-px flex-1 bg-accent/40" />
      </li>
    )

    return (
      <>
        <div className="mb-2 space-y-0.5 text-xs text-muted">
          {v.summary ? <p className="text-sm text-fg">{v.summary}</p> : null}
          <p className="flex flex-wrap items-center gap-x-3">
            <span className="font-mono">{windowLine(v.window)}</span>
            {tag ? (
              <span className="rounded border border-border px-1 text-[10px] uppercase">{tag}</span>
            ) : null}
            <span>{totalsLine(v.totals)}</span>
          </p>
        </div>
        {carryTo ? (
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2 rounded-md border border-warn/50 px-3 py-2 text-sm">
            <span className="text-warn">
              {v.is_today ? 'The day is over and work remains.' : 'Unfinished work remains.'}
            </span>
            <Button
              variant="primary"
              className={NAV}
              disabled={busy}
              onClick={() => carryOver(dayKey, carryTo.to)}
            >
              Carry over {carryTo.count} unfinished to{' '}
              {carryTo.to === today ? 'today' : formatDayKey(carryTo.to)}
            </Button>
          </div>
        ) : null}
        {leftoverYesterday > 0 ? (
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2 rounded-md border border-border px-3 py-2 text-sm">
            <span className="text-muted">
              Yesterday has {leftoverYesterday} unfinished block{leftoverYesterday === 1 ? '' : 's'}
              .
            </span>
            <Button
              className={NAV}
              disabled={busy}
              onClick={() => carryOver(shiftDayKey(today, -1), today)}
            >
              Carry over to today
            </Button>
          </div>
        ) : null}
        {v.blocks.length === 0 ? (
          <p className="text-sm text-muted">No blocks planned.</p>
        ) : (
          <ul className="divide-y divide-border">
            {marker === -1 ? nowRow : null}
            {v.blocks.map((b, i) => (
              <Fragment key={b.id}>
                <DayBlockCard
                  block={b}
                  tracks={tracks.data}
                  isCurrent={v.is_today && b.id === v.current_block_id}
                  actions={actions}
                />
                {marker === i ? nowRow : null}
              </Fragment>
            ))}
          </ul>
        )}
        {late ? <p className="mt-2 text-xs text-muted">{lateSuggestionText(late)}</p> : null}
        <CoveragePanel view={v} onAdd={addItem} busy={busy} />
        {v.deferred_notes ? (
          <div className="mt-3 border-t border-border pt-2">
            <h3 className="text-[11px] uppercase tracking-wider text-muted">Deferred</h3>
            <MathText text={v.deferred_notes} className="mt-1 text-xs text-muted" />
          </div>
        ) : null}
      </>
    )
  }

  return (
    <Card title={header} action={edit}>
      {body()}
      <SkipDialog block={skipping} open={skipping !== null} onClose={() => setSkipping(null)} />
    </Card>
  )
}
