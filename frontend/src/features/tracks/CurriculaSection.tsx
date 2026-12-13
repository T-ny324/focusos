import { useState, type KeyboardEvent } from 'react'
import { Button, Input, useToast } from '@/components/ui'
import { AddItemDialog } from './AddItemDialog'
import { useDeleteItem, useUpdateItem } from './api'
import { Bar } from './Bar'
import { LogProgressDialog } from './LogProgressDialog'
import { formatMinutesCompact, nextOrder, pctOf, sortItems } from './progress'
import { StatusPill } from './StatusPill'
import { TrackBadge } from './TrackBadge'
import type { CurriculumItemKind, CurriculumItemOut, Track, TrackProgress } from './types'

const CURRICULUM_KINDS: readonly CurriculumItemKind[] = ['milestone', 'lesson', 'resource']

/** One collapsible curriculum per track (BRIEF §3.5): ordered milestones/lessons/resources. */
export function CurriculaSection({
  tracks,
  items,
  progress,
}: {
  tracks: Track[]
  items: CurriculumItemOut[]
  progress: TrackProgress[]
}) {
  const byTrack = new Map<string, CurriculumItemOut[]>()
  for (const i of items) byTrack.set(i.track_key, [...(byTrack.get(i.track_key) ?? []), i])
  const prog = new Map(progress.map((p) => [p.track_key, p]))
  return (
    <section>
      <h2 className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted">Curricula</h2>
      <div className="space-y-1.5">
        {tracks.map((t) => (
          <TrackCurriculum
            key={t.key}
            track={t}
            items={sortItems(byTrack.get(t.key) ?? [])}
            progress={prog.get(t.key)}
          />
        ))}
      </div>
    </section>
  )
}

function TrackCurriculum({
  track,
  items,
  progress,
}: {
  track: Track
  items: CurriculumItemOut[]
  progress: TrackProgress | undefined
}) {
  const [addOpen, setAddOpen] = useState(false)
  const [logId, setLogId] = useState<number | null>(null)
  const update = useUpdateItem()
  const remove = useDeleteItem()
  const { toast } = useToast()
  const done = items.filter((i) => i.status === 'done').length
  const logItem = items.find((i) => i.id === logId) ?? null

  const setStatus = (item: CurriculumItemOut, checked: boolean) =>
    update.mutate({ id: item.id, patch: { status: checked ? 'done' : 'todo' } })
  const setOrder = (item: CurriculumItemOut, order: number) =>
    update.mutate({ id: item.id, patch: { order } })
  const del = (item: CurriculumItemOut) => {
    if (!window.confirm(`Delete “${item.title}”? Its progress log goes with it.`)) return
    remove.mutate(item.id, { onSuccess: () => toast(`Deleted “${item.title}”`, 'ok') })
  }

  return (
    <details className="group rounded-md border border-border bg-panel">
      <summary className="flex cursor-pointer list-none flex-wrap items-center gap-x-3 gap-y-1 px-3 py-1.5 text-sm select-none pointer-coarse:py-2.5 [&::-webkit-details-marker]:hidden">
        <span className="inline-block w-3 text-xs text-muted transition group-open:rotate-90">
          ▸
        </span>
        <TrackBadge
          trackKey={track.key}
          tracks={[track]}
          className="min-w-0 flex-1 text-sm sm:w-56 sm:flex-none"
        />
        <span className="w-20 font-mono text-xs text-muted">
          {done}/{items.length} done
        </span>
        <Bar
          pct={pctOf(done, items.length)}
          tone={done === items.length && items.length > 0 ? 'ok' : 'accent'}
          className="w-24"
        />
        {progress && progress.minutes_this_week > 0 ? (
          <span className="font-mono text-xs text-muted">
            {formatMinutesCompact(progress.minutes_this_week)} this week
          </span>
        ) : null}
      </summary>
      <div className="border-t border-border px-3 py-2">
        {items.length === 0 ? (
          <p className="py-1 text-xs text-muted">
            No items yet — add the first milestone (e.g. “blinky on dev board”).
          </p>
        ) : (
          <ul>
            {items.map((item) => (
              <li
                key={item.id}
                className="flex flex-wrap items-center gap-x-2 gap-y-1 border-t border-border/40 py-1.5 text-sm first:border-t-0 sm:grid sm:grid-cols-[auto_4.5rem_1fr_7rem_5rem_3rem_auto_auto] sm:border-t-0 sm:py-1"
              >
                <input
                  type="checkbox"
                  aria-label={`${item.title} done`}
                  checked={item.status === 'done'}
                  onChange={(e) => setStatus(item, e.target.checked)}
                  className="h-3.5 w-3.5 accent-[var(--color-accent)] pointer-coarse:h-5 pointer-coarse:w-5"
                />
                <span className="text-[10px] uppercase tracking-wider text-muted">{item.kind}</span>
                <span className="flex min-w-0 flex-1 basis-40 items-center gap-1.5 sm:basis-auto sm:flex-none">
                  <span
                    className={`truncate ${item.status === 'done' ? 'text-muted line-through' : ''}`}
                  >
                    {item.title}
                  </span>
                  {item.url ? (
                    <a
                      href={item.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="shrink-0 text-xs text-muted hover:text-fg pointer-coarse:p-2"
                      title={item.url}
                    >
                      ↗
                    </a>
                  ) : null}
                </span>
                <span className="flex items-center gap-1.5">
                  {item.progress_pct > 0 || item.time_spent_minutes > 0 ? (
                    <>
                      <Bar
                        pct={item.progress_pct}
                        tone={item.status === 'done' ? 'ok' : 'accent'}
                        className="w-12"
                      />
                      <span className="font-mono text-[11px] text-muted">
                        {item.progress_pct}% · {formatMinutesCompact(item.time_spent_minutes)}
                      </span>
                    </>
                  ) : null}
                </span>
                <StatusPill status={item.status} />
                <OrderCell
                  key={item.order}
                  order={item.order}
                  onCommit={(o) => setOrder(item, o)}
                />
                <Button className="px-2 py-0.5 text-xs" onClick={() => setLogId(item.id)}>
                  Log
                </Button>
                <button
                  type="button"
                  aria-label={`Delete ${item.title}`}
                  title="Delete"
                  onClick={() => del(item)}
                  className="px-1 text-muted hover:text-bad pointer-coarse:px-3 pointer-coarse:py-2"
                >
                  ×
                </button>
              </li>
            ))}
          </ul>
        )}
        <div className="mt-1.5 flex items-center gap-3">
          <Button className="px-2 py-0.5 text-xs" onClick={() => setAddOpen(true)}>
            Add item
          </Button>
          {items.length > 0 ? (
            <span className="text-[11px] text-muted pointer-coarse:hidden">
              Tick = done · order edits reorder · × deletes
            </span>
          ) : null}
        </div>
      </div>
      <AddItemDialog
        open={addOpen}
        onClose={() => setAddOpen(false)}
        trackKey={track.key}
        trackName={track.name}
        kinds={CURRICULUM_KINDS}
        defaultOrder={nextOrder(items)}
      />
      <LogProgressDialog item={logItem} onClose={() => setLogId(null)} />
    </details>
  )
}

/** Uncontrolled order input; Enter/blur commit when changed, Esc restores. */
function OrderCell({ order, onCommit }: { order: number; onCommit: (order: number) => void }) {
  const commit = (el: HTMLInputElement) => {
    const n = Number(el.value)
    if (el.value.trim() === '' || !Number.isInteger(n)) {
      el.value = String(order)
      return
    }
    if (n !== order) onCommit(n)
  }
  const keys = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') {
      e.preventDefault()
      e.currentTarget.blur()
    } else if (e.key === 'Escape') {
      e.currentTarget.value = String(order)
      e.currentTarget.blur()
    }
  }
  return (
    <Input
      type="number"
      inputMode="numeric"
      step={1}
      defaultValue={order}
      aria-label="order"
      className="w-16 py-0.5 text-right font-mono text-xs sm:w-full"
      onBlur={(e) => commit(e.currentTarget)}
      onKeyDown={keys}
    />
  )
}
