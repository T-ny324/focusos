import { useEffect, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { Button, Card, Input, Kbd, Select, useToast } from '@/components/ui'
import type { SelectOption } from '@/components/ui'
import { TrackBadge, tierColorClass } from '@/features/tracks'
import type { Track } from '@/features/tracks'
import { useSavePlan } from './api'
import { usePlannerHotkey } from './hotkeys'
import {
  blockMinutes,
  countByStatus,
  defaultBlockMinutes,
  intentionText,
  isDirty,
  isEditable,
  mergeServer,
  nextStartTime,
  overlaps,
  planVersion,
  reviewItemsLabel,
  rowsFromBlocks,
  sumByTier,
  toBlockIn,
  validateRows,
  type EditorRow,
} from './plan'
import { StatusPill } from './StatusPill'
import type { BlockKind, PlanOut, PresetKind } from './types'

const KIND_OPTIONS: SelectOption[] = (
  ['focus', 'review', 'habit', 'admin', 'project', 'break', 'meal', 'unavailable', 'stop'] as const
).map((k) => ({ value: k, label: k }))
const PRESET_OPTIONS: SelectOption[] = [
  { value: '', label: '— default' },
  { value: 'pomodoro', label: 'pomodoro' },
  { value: 'deepwork', label: 'deepwork' },
  { value: 'free', label: 'free' },
]

const GRID =
  'grid grid-cols-2 gap-2 md:grid-cols-[6.5rem_6.5rem_12rem_minmax(14rem,1fr)_9rem_6rem_8rem_8.5rem_2rem] md:items-center'
const FIELD_LABEL = 'mb-0.5 block text-xs text-muted md:hidden'

function toHM(minutes: number): string {
  const m = Math.max(0, Math.min(23 * 60 + 59, minutes))
  return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`
}

function parseAvail(value: string): number | null {
  if (value.trim() === '') return null
  const n = Number(value)
  return Number.isInteger(n) && n >= 0 ? n : null
}

export interface PlanEditorProps {
  dayKey: string
  plan: PlanOut | null
  tracks: Track[]
  windowStart: string
  presets: { pomodoro?: { work: number }; deepwork?: { work: number } } | undefined
}

/** The manual plan editor + summary strip. Mounted with `key={dayKey}` so state resets per day. */
export function PlanEditor({ dayKey, plan, tracks, windowStart, presets }: PlanEditorProps) {
  const [rows, setRows] = useState<EditorRow[]>(() => rowsFromBlocks(plan?.blocks ?? []))
  const [availText, setAvailText] = useState(plan ? String(plan.available_minutes) : '')
  const [seen, setSeen] = useState(planVersion(plan))
  const nextKey = useRef(0)
  const pendingFocus = useRef<string | null>(null)
  const save = useSavePlan()
  const { toast } = useToast()

  const available = parseAvail(availText)
  const dirty = isDirty(rows, available, plan)

  // Fold server changes (a block started/finished, a 2-minute block inserted) into the rows.
  const version = planVersion(plan)
  if (version !== seen) {
    setSeen(version)
    setRows((cur) => mergeServer(cur, plan?.blocks ?? [], dirty))
    if (!dirty && plan) setAvailText(String(plan.available_minutes))
  }

  useEffect(() => {
    if (pendingFocus.current === null) return
    document
      .querySelector<HTMLInputElement>(`[data-row="${pendingFocus.current}"] [data-field="action"]`)
      ?.focus()
    pendingFocus.current = null
  }, [rows])

  const patch = (key: string, change: Partial<EditorRow>) =>
    setRows((cur) => cur.map((r) => (r.key === key ? { ...r, ...change } : r)))

  const addBlock = () => {
    const last = rows[rows.length - 1]
    const track =
      tracks.find((t) => t.key === last?.track_key) ?? tracks.find((t) => t.tier === 1) ?? tracks[0]
    if (!track) {
      toast('No tracks loaded yet')
      return
    }
    const start = nextStartTime(rows, windowStart)
    const [h, m] = start.split(':').map(Number)
    const end = toHM(h * 60 + m + defaultBlockMinutes(track, presets))
    const key = `new${nextKey.current++}`
    pendingFocus.current = key
    setRows((cur) => [
      ...cur,
      {
        key,
        id: null,
        start,
        end,
        track_key: track.key,
        action: '',
        place: '',
        kind: 'focus',
        preset: '',
        review_item_ids: [],
        notes: '',
        optional: false,
        priority: 2,
        learning_track: null,
        mode: null,
        status: 'planned',
        skip_reason: null,
        actual_minutes: null,
      },
    ])
  }

  const submit = () => {
    if (save.isPending) return
    const problem = validateRows(rows)
    if (problem) {
      toast(problem, 'error')
      return
    }
    save.mutate(
      {
        day_key: dayKey,
        blocks: rows.map(toBlockIn),
        available_minutes: available,
        source: 'manual',
        expected_revision: plan?.revision ?? null,
      },
      {
        onSuccess: (saved) => {
          setSeen(planVersion(saved))
          setRows(rowsFromBlocks(saved.blocks))
          setAvailText(String(saved.available_minutes))
          toast('Plan saved', 'ok')
        },
      },
    )
  }

  usePlannerHotkey('n', addBlock, 'Add block')
  usePlannerHotkey('mod+s', submit, 'Save plan', { whileTyping: true })

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === 'Enter' && e.target instanceof HTMLInputElement) {
      e.preventDefault()
      submit()
    }
  }

  const planned = rows.reduce((sum, r) => sum + blockMinutes(r.start, r.end), 0)
  const byTier = sumByTier(
    rows.map((r) => ({ start: r.start, end: r.end, track_key: r.track_key })),
    tracks,
  )
  const counts = countByStatus(rows)
  const pairs = overlaps(rows.map((r) => ({ start: r.start, end: r.end })))
  const overlapped = new Set(pairs.flat())
  const over = available !== null && planned > available
  const trackOptions: SelectOption[] = [
    { value: '', label: '— none' },
    ...tracks.map((t) => ({ value: t.key, label: `${t.name} · T${t.tier}` })),
  ]

  return (
    <div className="space-y-4">
      <Card>
        <div className="flex flex-wrap items-end gap-x-8 gap-y-3">
          <div>
            <div className="text-xs text-muted">Planned</div>
            <div className={`font-mono text-lg ${over ? 'text-warn' : ''}`}>
              {planned}m<span className="text-sm text-muted"> / {available ?? '—'}m available</span>
            </div>
          </div>
          <label className="block">
            <span className="mb-1 block text-xs text-muted">Available minutes</span>
            <Input
              type="number"
              min={0}
              className="w-28"
              value={availText}
              placeholder="default"
              onChange={(e) => setAvailText(e.target.value)}
              aria-label="Available minutes"
            />
          </label>
          <div className="flex gap-5">
            {([1, 2, 3] as const).map((tier) => (
              <div key={tier}>
                <div className={`text-xs ${tierColorClass(tier)}`}>Tier {tier}</div>
                <div className="font-mono text-sm">{byTier[tier]}m</div>
              </div>
            ))}
          </div>
          <div className="text-xs text-muted">
            {(['planned', 'active', 'done', 'partial', 'skipped', 'moved'] as const)
              .filter((s) => counts[s] > 0)
              .map((s) => `${counts[s]} ${s}`)
              .join(' · ') || 'no blocks'}
          </div>
          <div className="flex items-center gap-3 sm:ml-auto">
            {dirty ? <span className="text-xs text-warn">● Unsaved changes</span> : null}
            <Button variant="primary" hotkey="mod+s" disabled={save.isPending} onClick={submit}>
              {save.isPending ? 'Saving…' : 'Save'}
            </Button>
          </div>
        </div>
        {over ? (
          <p className="mt-2 text-xs text-warn">
            Planned time exceeds available time by {planned - (available ?? 0)} min.
          </p>
        ) : null}
        {pairs.length > 0 ? (
          <p className="mt-2 text-xs text-warn">
            Overlap: {pairs.map(([a, b]) => `row ${a + 1} and row ${b + 1}`).join('; ')}.
          </p>
        ) : null}
      </Card>

      <Card
        title="Blocks"
        action={
          <Button className="px-2 py-0.5 text-xs" hotkey="n" onClick={addBlock}>
            Add block
          </Button>
        }
      >
        <div className="overflow-x-auto" onKeyDown={onKeyDown}>
          <div className="md:min-w-[62rem]">
            <div className={`${GRID} mb-1 hidden text-xs text-muted md:grid`}>
              <span>Start</span>
              <span>End</span>
              <span>Track</span>
              <span>Action</span>
              <span>Place</span>
              <span>Kind</span>
              <span>Preset</span>
              <span>Status</span>
              <span />
            </div>
            {rows.length === 0 ? (
              <p className="py-4 text-sm text-muted">
                No blocks.{' '}
                <span className="pointer-coarse:hidden">
                  Press <Kbd>n</Kbd> to add the first one.
                </span>
              </p>
            ) : null}
            {rows.map((r, i) => {
              const editable = isEditable(r.status)
              const deletable = r.status === 'planned'
              return (
                <div key={r.key} data-row={r.key} className="border-t border-border py-1.5">
                  <div className={GRID}>
                    <label className="block">
                      <span className={FIELD_LABEL}>Start</span>
                      <Input
                        type="time"
                        value={r.start}
                        disabled={!editable}
                        aria-label={`Row ${i + 1} start`}
                        onChange={(e) => patch(r.key, { start: e.target.value })}
                      />
                    </label>
                    <label className="block">
                      <span className={FIELD_LABEL}>End</span>
                      <Input
                        type="time"
                        value={r.end}
                        disabled={!editable}
                        aria-label={`Row ${i + 1} end`}
                        onChange={(e) => patch(r.key, { end: e.target.value })}
                      />
                    </label>
                    <label className="col-span-2 block md:col-span-1">
                      <span className={FIELD_LABEL}>Track</span>
                      <Select
                        options={trackOptions}
                        value={r.track_key}
                        disabled={!editable}
                        aria-label={`Row ${i + 1} track`}
                        onChange={(e) => patch(r.key, { track_key: e.target.value })}
                      />
                    </label>
                    <Input
                      className="col-span-2 md:col-span-1"
                      data-field="action"
                      value={r.action}
                      maxLength={300}
                      placeholder="The specific thing I will do"
                      aria-label={`Row ${i + 1} action`}
                      onChange={(e) => patch(r.key, { action: e.target.value })}
                    />
                    <Input
                      className="col-span-2 md:col-span-1"
                      value={r.place}
                      maxLength={80}
                      placeholder="where"
                      aria-label={`Row ${i + 1} place`}
                      onChange={(e) => patch(r.key, { place: e.target.value })}
                    />
                    <span className="flex flex-col gap-0.5">
                      <span className={FIELD_LABEL}>Kind</span>
                      <Select
                        options={KIND_OPTIONS}
                        value={r.kind}
                        aria-label={`Row ${i + 1} kind`}
                        onChange={(e) => patch(r.key, { kind: e.target.value as BlockKind })}
                      />
                      {reviewItemsLabel(r.kind, r.review_item_ids) ? (
                        <span className="text-xs text-muted">
                          {reviewItemsLabel(r.kind, r.review_item_ids)}
                        </span>
                      ) : null}
                    </span>
                    <label className="block">
                      <span className={FIELD_LABEL}>Preset</span>
                      <Select
                        options={PRESET_OPTIONS}
                        value={r.preset}
                        aria-label={`Row ${i + 1} preset`}
                        onChange={(e) =>
                          patch(r.key, { preset: e.target.value as PresetKind | '' })
                        }
                      />
                    </label>
                    <span className="flex flex-col items-start justify-center gap-0.5">
                      <StatusPill status={r.status} skipReason={r.skip_reason} />
                      {r.actual_minutes !== null ? (
                        <span className="font-mono text-xs text-muted">
                          {r.actual_minutes} / {blockMinutes(r.start, r.end)}m
                        </span>
                      ) : null}
                    </span>
                    <button
                      type="button"
                      disabled={!deletable}
                      aria-label={`Delete row ${i + 1}`}
                      title={
                        deletable
                          ? 'Delete block'
                          : 'Skipped, started and finished blocks stay on record'
                      }
                      className="rounded border border-border px-2 text-sm text-muted hover:text-bad disabled:opacity-30 disabled:hover:text-muted pointer-coarse:min-h-11 md:border-0 md:px-1 md:text-lg md:leading-none"
                      onClick={() => setRows((cur) => cur.filter((x) => x.key !== r.key))}
                    >
                      <span className="md:hidden">Delete</span>
                      <span className="hidden md:inline">×</span>
                    </button>
                  </div>
                  <div className="mt-1 flex items-center gap-3 pl-1">
                    <Input
                      className="min-w-0 flex-1"
                      value={r.notes}
                      maxLength={4000}
                      placeholder="notes / details"
                      aria-label={`Row ${i + 1} notes`}
                      onChange={(e) => patch(r.key, { notes: e.target.value })}
                    />
                    <label className="flex shrink-0 items-center gap-1.5 text-xs text-muted pointer-coarse:min-h-11">
                      <input
                        type="checkbox"
                        checked={r.optional}
                        aria-label={`Row ${i + 1} optional`}
                        onChange={(e) => patch(r.key, { optional: e.target.checked })}
                      />
                      optional
                    </label>
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-x-3 pl-1 text-xs text-muted">
                    {r.track_key ? <TrackBadge trackKey={r.track_key} tracks={tracks} /> : null}
                    <span className="truncate">{intentionText(r)}</span>
                    <span className="font-mono">{blockMinutes(r.start, r.end)}m</span>
                    {overlapped.has(i) ? (
                      <span className="text-warn">overlaps another row</span>
                    ) : null}
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      </Card>
    </div>
  )
}
