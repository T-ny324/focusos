import { useLayoutEffect, useRef } from 'react'
import { formatDayKey } from '@/lib/time'
import { WEEKDAY_LABELS, heatmapGrid, monthLabels } from './heatmap'
import type { HabitHeatmap, HeatmapCell } from './types'

const CELL = 12
const GAP = 3
const PITCH = CELL + GAP
const HEADER = 14
const LABEL_ROWS = [0, 2, 4, 6] // Mon, Wed, Fri, Sun

/**
 * GitHub-style grid: one column per ISO week, Monday at the top, oldest week on the left (when it
 * scrolls, it opens scrolled to the newest week).
 * checked → ok, unchecked → panel-2, before the habit existed → dimmed; today is outlined.
 */
export function HeatmapView({
  heatmap,
  createdDay,
}: {
  heatmap: HabitHeatmap
  createdDay?: string
}) {
  const columns = heatmapGrid(heatmap.cells)
  const months = monthLabels(columns)
  const todayKey = heatmap.cells.reduce<string | null>(
    (latest, c) => (latest === null || c.day_key > latest ? c.day_key : latest),
    null,
  )
  const width = Math.max(0, columns.length * PITCH - GAP)
  // When the grid is wider than its box (phones), open on the latest weeks, not the oldest.
  const scroller = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    const el = scroller.current
    if (el) el.scrollLeft = el.scrollWidth
  }, [width])
  return (
    <div className="flex gap-2 text-[10px] leading-none text-muted">
      <div className="relative w-7 shrink-0" style={{ height: HEADER + 7 * PITCH - GAP }}>
        {LABEL_ROWS.map((row) => (
          <span key={row} className="absolute" style={{ top: HEADER + row * PITCH + 2 }}>
            {WEEKDAY_LABELS[row]}
          </span>
        ))}
      </div>
      <div ref={scroller} className="min-w-0 overflow-x-auto">
        <div className="relative" style={{ width, height: HEADER }}>
          {months.map((m) => (
            <span key={m.column} className="absolute" style={{ left: m.column * PITCH }}>
              {m.label}
            </span>
          ))}
        </div>
        <div
          className="grid"
          style={{
            gridTemplateRows: `repeat(7, ${CELL}px)`,
            gridAutoFlow: 'column',
            gridAutoColumns: `${CELL}px`,
            gap: GAP,
          }}
        >
          {columns.map((column, c) =>
            column.map((cell, r) => (
              <Cell
                key={`${c}-${r}`}
                cell={cell}
                isToday={cell !== null && cell.day_key === todayKey}
                beforeCreated={
                  cell !== null && createdDay !== undefined && cell.day_key < createdDay
                }
              />
            )),
          )}
        </div>
        <div className="mt-2 flex items-center gap-3">
          <span>last {heatmap.weeks} weeks</span>
          <span className="flex items-center gap-1">
            <i className="inline-block h-2.5 w-2.5 rounded-[2px] bg-panel-2" /> not checked
          </span>
          <span className="flex items-center gap-1">
            <i className="inline-block h-2.5 w-2.5 rounded-[2px] bg-ok" /> checked
          </span>
        </div>
      </div>
    </div>
  )
}

function Cell({
  cell,
  isToday,
  beforeCreated,
}: {
  cell: HeatmapCell | null
  isToday: boolean
  beforeCreated: boolean
}) {
  if (cell === null) return <span aria-hidden="true" />
  const state = cell.checked
    ? 'checked'
    : beforeCreated
      ? 'before this habit existed'
      : 'not checked'
  const colour = cell.checked ? 'bg-ok' : beforeCreated ? 'bg-panel-2/40' : 'bg-panel-2'
  return (
    <span
      title={`${formatDayKey(cell.day_key)} · ${state}`}
      className={`rounded-[2px] ${colour} ${isToday ? 'ring-1 ring-accent ring-inset' : ''}`}
    />
  )
}
