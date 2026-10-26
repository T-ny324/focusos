import { useState } from 'react'
import { Button, Card, Kbd } from '@/components/ui'
import { useHotkey } from '@/lib/hotkeys'
import { AddItemDialog } from './AddItemDialog'
import { Bar } from './Bar'
import { useLatest } from './hooks'
import { LogProgressDialog } from './LogProgressDialog'
import { formatMinutesCompact, lastNotesLine, nextOrder, pctOf } from './progress'
import { StatusPill } from './StatusPill'
import type { CurriculumItemOut, Track, TrackProgress } from './types'

export const TI_KEY = 'tradinginterview'
const HOTKEY_GROUP = 'Tracks'

/**
 * TradingInterview module tracker: outbound link + manual logging only (BRIEF §2). `modules` are
 * the track's `kind=module` items in listing order; `progress` is the track's row from /progress.
 */
export function TradingInterviewPanel({
  track,
  modules,
  progress,
  loading,
}: {
  track: Track | undefined
  modules: CurriculumItemOut[]
  progress: TrackProgress | undefined
  loading: boolean
}) {
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [logId, setLogId] = useState<number | null>(null)
  const [addOpen, setAddOpen] = useState(false)
  const dialogOpen = logId !== null || addOpen
  const url = track?.url ?? null
  const latest = useLatest({ modules, selectedId, url })

  const selected = modules.find((m) => m.id === selectedId) ?? null
  const logItem = modules.find((m) => m.id === logId) ?? null
  const done = modules.filter((m) => m.status === 'done').length
  const spent = modules.reduce((sum, m) => sum + m.time_spent_minutes, 0)

  function openSite() {
    const target = latest.current.url
    if (target) window.open(target, '_blank', 'noopener,noreferrer')
  }
  function logSelected() {
    const { modules: list, selectedId: id } = latest.current
    const target = list.find((m) => m.id === id) ?? list.find((m) => m.status !== 'done') ?? list[0]
    if (!target) return
    setSelectedId(target.id)
    setLogId(target.id)
  }
  function move(delta: 1 | -1) {
    const { modules: list, selectedId: id } = latest.current
    if (list.length === 0) return
    const idx = list.findIndex((m) => m.id === id)
    const next =
      idx < 0
        ? delta > 0
          ? 0
          : list.length - 1
        : Math.min(list.length - 1, Math.max(0, idx + delta))
    setSelectedId(list[next].id)
  }

  const hot = { group: HOTKEY_GROUP, enabled: !dialogOpen }
  useHotkey('o', openSite, 'Open TradingInterview', {
    ...hot,
    enabled: hot.enabled && url !== null,
  })
  useHotkey('l', logSelected, 'Log progress on selected module', hot)
  useHotkey('n', () => setAddOpen(true), 'Add TradingInterview module', hot)
  useHotkey('j', () => move(1), 'Select next module', hot)
  useHotkey('k', () => move(-1), 'Select previous module', hot)

  return (
    <Card
      title={
        <span className="flex items-center gap-2">
          TradingInterview
          {track ? (
            <span className="font-normal normal-case tracking-normal">· {track.name}</span>
          ) : null}
        </span>
      }
      action={
        <div className="flex items-center gap-2">
          {url ? (
            <a
              href={url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-2 rounded-md border border-border px-3 py-1.5 text-sm font-medium text-fg transition hover:bg-panel-2"
            >
              Open TradingInterview ↗<Kbd>o</Kbd>
            </a>
          ) : null}
          <Button hotkey="n" onClick={() => setAddOpen(true)} disabled={!track}>
            Add module
          </Button>
        </div>
      }
    >
      <div className="mb-3 flex flex-wrap items-baseline gap-x-5 gap-y-1 text-sm">
        <span>
          <span className="font-semibold">{done}</span>
          <span className="text-muted"> / {modules.length} modules done</span>
        </span>
        <span>
          <span className="font-semibold">
            {progress ? formatMinutesCompact(progress.minutes_this_week) : '…'}
          </span>
          <span className="text-muted">
            {' '}
            logged on modules this week
            {progress
              ? progress.weekly_target_minutes > 0
                ? ` of ${formatMinutesCompact(progress.weekly_target_minutes)} (${pctOf(progress.minutes_this_week, progress.weekly_target_minutes)}%)`
                : ' · no weekly target'
              : ''}
          </span>
        </span>
        <span className="text-muted">{formatMinutesCompact(spent)} logged in total</span>
        {progress ? (
          <Bar
            pct={
              progress.weekly_target_minutes > 0
                ? (progress.minutes_this_week / progress.weekly_target_minutes) * 100
                : 0
            }
            tone={
              progress.weekly_target_minutes > 0 &&
              progress.minutes_this_week >= progress.weekly_target_minutes
                ? 'ok'
                : 'accent'
            }
            className="w-32 self-center"
          />
        ) : null}
      </div>

      {modules.length === 0 ? (
        <p className="text-sm text-muted">
          {loading ? (
            'Loading modules…'
          ) : (
            <>
              No modules yet. Press <Kbd>n</Kbd> to add the first course module, then log progress
              with <Kbd>l</Kbd>.
            </>
          )}
        </p>
      ) : (
        <ul role="listbox" aria-label="TradingInterview modules" className="-mx-2">
          {modules.map((m) => {
            const isSelected = m.id === selectedId
            const note = lastNotesLine(m.notes)
            return (
              <li
                key={m.id}
                role="option"
                aria-selected={isSelected}
                onClick={() => setSelectedId(m.id)}
                onDoubleClick={() => {
                  setSelectedId(m.id)
                  setLogId(m.id)
                }}
                className={`grid cursor-default grid-cols-[1fr_9rem_6rem_6rem_auto] items-center gap-x-3 rounded-md border-l-2 px-2 py-1.5 text-sm ${
                  isSelected ? 'border-accent bg-panel-2' : 'border-transparent hover:bg-panel-2/60'
                }`}
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="w-5 shrink-0 text-right font-mono text-[11px] text-muted">
                      {m.order}
                    </span>
                    <span className={`truncate ${m.status === 'done' ? 'text-muted' : ''}`}>
                      {m.title}
                    </span>
                    {m.url ? (
                      <a
                        href={m.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        onClick={(e) => e.stopPropagation()}
                        className="shrink-0 text-xs text-muted hover:text-fg"
                        title={m.url}
                      >
                        ↗
                      </a>
                    ) : null}
                  </div>
                  {note ? (
                    <div className="truncate pl-7 text-xs text-muted" title={m.notes ?? undefined}>
                      {note}
                    </div>
                  ) : null}
                </div>
                <div className="flex items-center gap-2">
                  <Bar pct={m.progress_pct} tone={m.status === 'done' ? 'ok' : 'accent'} />
                  <span className="w-9 text-right font-mono text-xs text-muted">
                    {m.progress_pct}%
                  </span>
                </div>
                <span className="font-mono text-xs text-muted" title="time spent / estimate">
                  {formatMinutesCompact(m.time_spent_minutes)}
                  {m.est_minutes !== null ? ` / ~${formatMinutesCompact(m.est_minutes)}` : ''}
                </span>
                <StatusPill status={m.status} />
                <Button
                  className="px-2 py-0.5 text-xs"
                  hotkey={isSelected ? 'l' : undefined}
                  onClick={(e) => {
                    e.stopPropagation()
                    setSelectedId(m.id)
                    setLogId(m.id)
                  }}
                >
                  Log
                </Button>
              </li>
            )
          })}
        </ul>
      )}
      {modules.length > 0 ? (
        <p className="mt-2 text-xs text-muted">
          <Kbd>j</Kbd> <Kbd>k</Kbd> select · <Kbd>l</Kbd> log progress
          {selected ? ` on “${selected.title}”` : ''}
        </p>
      ) : null}

      <LogProgressDialog item={logItem} onClose={() => setLogId(null)} />
      {track ? (
        <AddItemDialog
          open={addOpen}
          onClose={() => setAddOpen(false)}
          trackKey={track.key}
          trackName={track.name}
          kinds={['module']}
          defaultOrder={nextOrder(modules)}
        />
      ) : null}
    </Card>
  )
}
