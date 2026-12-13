import { useRef, useState, type FormEvent, type RefObject } from 'react'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { Dialog } from '@/components/ui/Dialog'
import { Field, Input, inputClass } from '@/components/ui/Input'
import { Segmented, type SegmentOption } from '@/components/ui/Segmented'
import { useHotkey } from '@/lib/hotkeys'
import { useIsPhone } from '@/lib/media'
import { formatDayKey } from '@/lib/time'
import { HabitChecklist } from './HabitChecklist'
import { HeatmapView } from './HeatmapView'
import {
  useArchiveHabit,
  useCreateHabit,
  useHabitHeatmap,
  useHabits,
  useHabitsToday,
  useStreaks,
  useUpdateHabit,
} from './api'
import { formatRate } from './heatmap'
import { cadenceLabel, createdDayKey, defaultTarget, formatStreak, streakUnit } from './model'
import type { HabitCadence, HabitOut, HabitTodayItem, HabitUpdate, StreakInfo } from './types'

const HEATMAP_WEEKS = 26
const CADENCE_OPTIONS: SegmentOption<HabitCadence>[] = [
  { value: 'daily', label: 'daily' },
  { value: 'weekly', label: 'weekly' },
]

/** "1" … "7" only; an emptied field is invalid rather than NaN. */
function parseTarget(raw: string): number | null {
  const n = Number(raw)
  return raw.trim() !== '' && Number.isInteger(n) && n >= 1 && n <= 7 ? n : null
}

export function HabitsPage() {
  const today = useHabitsToday()
  const streaks = useStreaks()
  const all = useHabits(true)
  const nameRef = useRef<HTMLInputElement>(null)
  useHotkey('n', () => nameRef.current?.focus(), 'New habit', { group: 'Habits' })

  const phone = useIsPhone()
  const [adding, setAdding] = useState(false)

  const streakById = new Map((streaks.data ?? []).map((s) => [s.habit_id, s]))
  const archived = (all.data ?? []).filter((h) => !h.active)

  if (phone) {
    // Phone: today's big toggles first; each habit's details fold open on tap; adding is a sheet.
    return (
      <div className="space-y-4">
        <Card
          title={today.data ? `Today · ${formatDayKey(today.data.day_key)}` : 'Today'}
          action={
            today.data ? (
              <span className="font-mono text-sm text-muted">
                {today.data.checked}/{today.data.total}
              </span>
            ) : null
          }
        >
          <HabitChecklist large />
        </Card>

        {(today.data?.items ?? []).map((item) => (
          <HabitCard
            key={item.habit.id}
            item={item}
            streak={streakById.get(item.habit.id)}
            collapsible
          />
        ))}

        <Button className="w-full" onClick={() => setAdding(true)}>
          Add habit
        </Button>
        <Dialog open={adding} onClose={() => setAdding(false)} title="Add habit">
          <AddHabitForm nameRef={nameRef} onAdded={() => setAdding(false)} />
        </Dialog>

        {archived.length > 0 ? <ArchivedList habits={archived} /> : null}
        <p className="px-1 text-xs text-muted">
          Never miss twice: one miss is fine; a second in a row gets flagged.
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <header>
        <h1 className="text-xl font-semibold">Habits</h1>
        <p className="text-xs text-muted">
          Never miss twice: one miss is fine; a second in a row gets flagged. Streaks count days for
          every-day habits and ISO weeks (Mon–Sun) for everything else.
        </p>
      </header>

      <Card
        title={today.data ? `Today · ${formatDayKey(today.data.day_key)}` : 'Today'}
        action={
          today.data ? (
            <span className="font-mono text-sm text-muted">
              {today.data.checked}/{today.data.total}
            </span>
          ) : null
        }
      >
        <HabitChecklist />
      </Card>

      <Card title="Add habit">
        <AddHabitForm nameRef={nameRef} />
      </Card>

      {(today.data?.items ?? []).map((item) => (
        <HabitCard key={item.habit.id} item={item} streak={streakById.get(item.habit.id)} />
      ))}

      {archived.length > 0 ? <ArchivedList habits={archived} /> : null}
    </div>
  )
}

// --- add ---------------------------------------------------------------------------------------

function AddHabitForm({
  nameRef,
  onAdded,
}: {
  nameRef: RefObject<HTMLInputElement | null>
  /** Called after a habit was created (the phone closes its sheet). */
  onAdded?: () => void
}) {
  const create = useCreateHabit()
  const [name, setName] = useState('')
  const [cadence, setCadence] = useState<HabitCadence>('daily')
  const [target, setTarget] = useState(String(defaultTarget('daily')))
  const targetValue = parseTarget(target)
  const valid = name.trim().length > 0 && targetValue !== null

  function submit(e: FormEvent) {
    e.preventDefault()
    if (!valid || targetValue === null || create.isPending) return
    create.mutate(
      { name: name.trim(), cadence, target_per_week: targetValue },
      {
        onSuccess: () => {
          setName('')
          onAdded?.()
        },
      },
    )
  }
  function changeCadence(next: HabitCadence) {
    setCadence(next)
    setTarget(String(defaultTarget(next)))
  }

  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
      <Field label="Name" className="basis-full sm:basis-0 sm:flex-1">
        {/* Raw <input>: the shared Input doesn't forward a ref yet (see "Needs from integration"). */}
        <input
          ref={nameRef}
          className={inputClass}
          value={name}
          onChange={(e) => setName(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Escape') e.currentTarget.blur()
          }}
          placeholder="e.g. Up by 08:00"
          maxLength={120}
          autoComplete="off"
        />
      </Field>
      <div>
        <div className="mb-1 text-xs font-medium text-muted">Cadence</div>
        <Segmented options={CADENCE_OPTIONS} value={cadence} onChange={changeCadence} />
      </div>
      <Field label="Target / week" className="w-24">
        <Input
          type="number"
          min={1}
          max={7}
          value={target}
          onChange={(e) => setTarget(e.target.value)}
        />
      </Field>
      <Button type="submit" variant="primary" disabled={!valid || create.isPending} hotkey="⏎">
        Add
      </Button>
      <span className="pb-2 text-xs text-muted pointer-coarse:hidden">
        <kbd>n</kbd> focuses the name
      </span>
    </form>
  )
}

// --- per-habit section -------------------------------------------------------------------------

function HabitCard({
  item,
  streak,
  collapsible = false,
}: {
  item: HabitTodayItem
  streak: StreakInfo | undefined
  /** Phone: a one-line summary that expands to the full card on tap. */
  collapsible?: boolean
}) {
  const { habit } = item
  const [open, setOpen] = useState(!collapsible)
  const heatmap = useHabitHeatmap(habit.id, HEATMAP_WEEKS, open)
  const [editing, setEditing] = useState(false)
  const [archiving, setArchiving] = useState(false)
  const unit = streakUnit(habit)

  const summary = collapsible ? (
    <button
      type="button"
      aria-expanded={open}
      onClick={() => setOpen((o) => !o)}
      className="flex min-h-11 w-full items-center gap-3 text-left"
    >
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm font-semibold">{habit.name}</span>
        <span className="block text-xs text-muted">
          {cadenceLabel(habit)} · this week{' '}
          {streak ? `${streak.checks_this_week}/${habit.target_per_week}` : '—'}
          {item.never_miss_twice_warning ? (
            <span className="text-warn"> · never miss twice</span>
          ) : null}
        </span>
      </span>
      <span className="shrink-0 font-mono text-sm text-muted">
        {streak ? formatStreak(streak.current_streak, unit) : '—'}
      </span>
      <span
        aria-hidden="true"
        className={`shrink-0 text-muted transition ${open ? 'rotate-90' : ''}`}
      >
        ›
      </span>
    </button>
  ) : null

  if (collapsible && !open) return <Card>{summary}</Card>

  return (
    <Card>
      {summary}
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="min-w-0">
          {collapsible ? null : (
            <div className="flex items-baseline gap-2">
              <h2 className="truncate text-sm font-semibold">{habit.name}</h2>
              <span className="shrink-0 text-xs text-muted">{cadenceLabel(habit)}</span>
            </div>
          )}
          {habit.description ? (
            <p className="mt-0.5 text-xs text-muted">{habit.description}</p>
          ) : null}
        </div>
        <div className="flex shrink-0 gap-1.5">
          <Button onClick={() => setEditing(true)}>Edit</Button>
          <Button variant="danger" onClick={() => setArchiving(true)}>
            Archive
          </Button>
        </div>
      </div>

      <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-5">
        <Stat
          label="Current streak"
          value={streak ? formatStreak(streak.current_streak, unit, 'long') : '—'}
        />
        <Stat
          label="Longest"
          value={streak ? formatStreak(streak.longest_streak, unit, 'long') : '—'}
        />
        <Stat
          label="This week"
          value={streak ? `${streak.checks_this_week}/${habit.target_per_week}` : '—'}
          sub={
            item.never_miss_twice_warning
              ? 'never miss twice'
              : item.missed_yesterday
                ? 'missed yesterday'
                : item.checked
                  ? 'checked today'
                  : 'not yet today'
          }
          subTone={item.never_miss_twice_warning ? 'warn' : 'muted'}
        />
        <Stat
          label={`Last ${HEATMAP_WEEKS} weeks`}
          value={heatmap.data ? formatRate(heatmap.data.completion_rate) : '—'}
          sub="days checked since created"
        />
        <Stat
          label="Last checked"
          value={
            streak
              ? streak.last_checked_day
                ? formatDayKey(streak.last_checked_day)
                : 'never'
              : '—'
          }
        />
      </dl>

      <div className="mt-4">
        {heatmap.isError ? (
          <p className="text-xs text-bad">Couldn&apos;t load the heatmap.</p>
        ) : heatmap.data ? (
          <HeatmapView heatmap={heatmap.data} createdDay={createdDayKey(habit.created_at)} />
        ) : (
          <div className="h-[119px]" />
        )}
      </div>

      {editing ? <EditHabitDialog habit={habit} onClose={() => setEditing(false)} /> : null}
      {archiving ? <ArchiveDialog habit={habit} onClose={() => setArchiving(false)} /> : null}
    </Card>
  )
}

function Stat({
  label,
  value,
  sub,
  subTone = 'muted',
}: {
  label: string
  value: string
  sub?: string
  subTone?: 'muted' | 'warn'
}) {
  return (
    <div>
      <dt className="text-[11px] uppercase tracking-wider text-muted">{label}</dt>
      <dd className="text-base font-semibold">{value}</dd>
      {sub ? (
        <dd className={`text-xs ${subTone === 'warn' ? 'text-warn' : 'text-muted'}`}>{sub}</dd>
      ) : null}
    </div>
  )
}

// --- dialogs -----------------------------------------------------------------------------------

/** Mounted only while open so its fields start from the current habit every time. */
function EditHabitDialog({ habit, onClose }: { habit: HabitOut; onClose: () => void }) {
  const update = useUpdateHabit()
  const [name, setName] = useState(habit.name)
  const [description, setDescription] = useState(habit.description ?? '')
  const [cadence, setCadence] = useState<HabitCadence>(habit.cadence)
  const [target, setTarget] = useState(String(habit.target_per_week))
  const targetValue = parseTarget(target)
  const valid = name.trim().length > 0 && targetValue !== null

  function submit(e: FormEvent) {
    e.preventDefault()
    if (!valid || targetValue === null || update.isPending) return
    const body: HabitUpdate = {}
    if (name.trim() !== habit.name) body.name = name.trim()
    if ((description.trim() || null) !== habit.description)
      body.description = description.trim() || null
    if (cadence !== habit.cadence) body.cadence = cadence
    if (targetValue !== habit.target_per_week) body.target_per_week = targetValue
    if (Object.keys(body).length === 0) {
      onClose()
      return
    }
    update.mutate({ id: habit.id, body }, { onSuccess: onClose })
  }

  return (
    <Dialog
      open
      onClose={onClose}
      title={`Edit ${habit.name}`}
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button
            type="submit"
            form="edit-habit"
            variant="primary"
            disabled={!valid || update.isPending}
            hotkey="⏎"
          >
            Save
          </Button>
        </>
      }
    >
      <form id="edit-habit" onSubmit={submit} className="space-y-3">
        <Field label="Name">
          <Input
            autoFocus
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={120}
            autoComplete="off"
          />
        </Field>
        <Field label="Description" hint="Optional. Shown under the name on this page.">
          <Input value={description} onChange={(e) => setDescription(e.target.value)} />
        </Field>
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <div className="mb-1 text-xs font-medium text-muted">Cadence</div>
            <Segmented
              options={CADENCE_OPTIONS}
              value={cadence}
              onChange={(next) => {
                setCadence(next)
                setTarget(String(defaultTarget(next)))
              }}
            />
          </div>
          <Field
            label="Target / week"
            className="w-24"
            hint={
              cadence === 'daily' && targetValue !== null && targetValue < 7
                ? 'Streak counted in weeks, not days.'
                : undefined
            }
          >
            <Input
              type="number"
              min={1}
              max={7}
              value={target}
              onChange={(e) => setTarget(e.target.value)}
            />
          </Field>
        </div>
      </form>
    </Dialog>
  )
}

function ArchiveDialog({ habit, onClose }: { habit: HabitOut; onClose: () => void }) {
  const archive = useArchiveHabit()
  return (
    <Dialog
      open
      onClose={onClose}
      title="Archive habit?"
      width="max-w-md"
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button
            autoFocus
            variant="danger"
            disabled={archive.isPending}
            onClick={() => archive.mutate(habit.id, { onSuccess: onClose })}
            hotkey="⏎"
          >
            Archive
          </Button>
        </>
      }
    >
      <p className="text-sm">
        <span className="font-medium">{habit.name}</span> disappears from the list and from Today.
        Its history is kept and it can be restored from the archived list below.
      </p>
    </Dialog>
  )
}

// --- archived ----------------------------------------------------------------------------------

function ArchivedList({ habits }: { habits: HabitOut[] }) {
  const update = useUpdateHabit()
  return (
    <Card title={`Archived (${habits.length})`}>
      <ul className="space-y-1 text-sm">
        {habits.map((h) => (
          <li key={h.id} className="flex items-center gap-3 text-muted">
            <span className="min-w-0 flex-1 truncate">{h.name}</span>
            <span className="text-xs">{cadenceLabel(h)}</span>
            <Button
              className="px-2 py-0.5 text-xs"
              disabled={update.isPending}
              onClick={() => update.mutate({ id: h.id, body: { active: true } })}
            >
              Restore
            </Button>
          </li>
        ))}
      </ul>
    </Card>
  )
}
