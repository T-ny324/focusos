import { useEffect } from 'react'
import {
  Card,
  Field,
  Kbd,
  Segmented,
  Select,
  useToast,
  type SegmentOption,
  type SelectOption,
} from '@/components/ui'
import { StatsAttributesEditor } from '@/features/profile'
import { LearningTracksEditor } from '@/features/tutor'
import { formatMinutes } from '@/lib/time'
import { useHealth, useModules, usePrefs, useSetPref, type PrefChange } from './api'
import { WEEKDAY_LABELS, WEEKDAYS, hoursToMinutes, minutesToHours, weeklyTotal } from './capacity'
import { QUESTION_KIND_LABELS, QUESTION_KINDS, mvdSummary, withQuestionCount } from './mvd'
import { Labelled, NumberField, TimeField } from './PrefField'
import { applyTheme } from './theme'
import type {
  MinimumViableDay,
  PresetKind,
  Prefs,
  Presets,
  Theme,
  TierKey,
  WeekdayKey,
} from './types'

/** Save one key. Each field calls this on blur/Enter, so a page edit is one PUT per key. */
type Save = (change: PrefChange, onError?: () => void) => void

interface CardProps {
  p: Prefs
  save: Save
}

const TIERS: { key: TierKey; label: string }[] = [
  { key: '1', label: 'Tier 1 · core practice' },
  { key: '2', label: 'Tier 2 · deep skills' },
  { key: '3', label: 'Tier 3 · brain gym' },
]

const PRESET_KINDS: readonly PresetKind[] = ['pomodoro', 'deepwork', 'free']
const PRESET_OPTIONS: SelectOption[] = [
  { value: 'pomodoro', label: 'Pomodoro' },
  { value: 'deepwork', label: 'Deep work' },
  { value: 'free', label: 'Free (no timer)' },
]
const THEME_OPTIONS: SegmentOption<Theme>[] = [
  { value: 'dark', label: 'Dark' },
  { value: 'light', label: 'Light' },
]
const HABITS_OPTIONS: SegmentOption<'all' | 'none'>[] = [
  { value: 'all', label: 'All required' },
  { value: 'none', label: 'Not required' },
]

function isPresetKind(value: string): value is PresetKind {
  return (PRESET_KINDS as readonly string[]).includes(value)
}

function useSavePref(): Save {
  const setPref = useSetPref()
  const { toast, toastError } = useToast()
  return (change, onError) => {
    setPref.mutate(change, {
      onSuccess: () => toast('Saved', 'ok'),
      onError: (err) => {
        onError?.()
        toastError(err, `Could not save ${change.key}`)
      },
    })
  }
}

export function SettingsPage() {
  const prefs = usePrefs()
  const save = useSavePref()
  const theme = prefs.data?.theme
  // Apply the persisted theme whenever this page has it (Layout should do this globally on boot).
  useEffect(() => {
    if (theme) applyTheme(theme)
  }, [theme])

  return (
    <div className="space-y-4">
      <header className="flex items-baseline justify-between">
        <h1 className="text-lg font-semibold tracking-tight">Settings</h1>
        <p className="text-xs text-muted pointer-coarse:hidden">
          Fields save on blur or <Kbd>enter</Kbd> · <Kbd>esc</Kbd> reverts
        </p>
      </header>
      {prefs.data ? (
        <PrefCards p={prefs.data} save={save} />
      ) : prefs.isError ? (
        <p className="text-sm text-bad">Could not load preferences.</p>
      ) : (
        <p className="text-sm text-muted">Loading preferences…</p>
      )}
      <AboutCard />
    </div>
  )
}

function PrefCards({ p, save }: CardProps) {
  return (
    <>
      <DayShapeCard p={p} save={save} />
      <CapacityCard p={p} save={save} />
      <PresetsCard p={p} save={save} />
      <TierWeightsCard p={p} save={save} />
      <MvdCard p={p} save={save} />
      <LearningTracksCard />
      <StatsCard p={p} save={save} />
      <AppearanceCard p={p} save={save} />
    </>
  )
}

function DayShapeCard({ p, save }: CardProps) {
  const pw = p.plan_window
  return (
    <Card title="Day shape">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
        <TimeField
          label="Wake"
          value={p.wake_time}
          onCommit={(v) => save({ key: 'wake_time', value: v })}
        />
        <TimeField
          label="Sleep"
          value={p.sleep_time}
          onCommit={(v) => save({ key: 'sleep_time', value: v })}
        />
        <TimeField
          label="Plan from"
          value={pw.start}
          onCommit={(v) => save({ key: 'plan_window', value: { ...pw, start: v } })}
        />
        <TimeField
          label="Plan until"
          value={pw.end}
          onCommit={(v) => save({ key: 'plan_window', value: { ...pw, end: v } })}
        />
        <TimeField
          label="Shutdown"
          value={p.shutdown_time}
          onCommit={(v) => save({ key: 'shutdown_time', value: v })}
        />
      </div>
      <p className="mt-3 text-xs text-muted">
        Day rolls over at 04:00 Europe/London (server setting{' '}
        <code className="font-mono">FOCUSOS_DAY_ROLLOVER_HOUR</code>).
      </p>
    </Card>
  )
}

function CapacityCard({ p, save }: CardProps) {
  const total = weeklyTotal(p.budget_minutes)
  const setDay = (day: WeekdayKey, hours: number) => {
    const next: Record<WeekdayKey, number> = { ...p.budget_minutes }
    next[day] = hoursToMinutes(hours)
    save({ key: 'budget_minutes', value: next })
  }
  return (
    <Card
      title="Capacity"
      action={
        <span className="text-xs text-muted">
          Weekly total <span className="font-medium text-fg">{formatMinutes(total)}</span> · {total}{' '}
          min
        </span>
      }
    >
      <div className="grid grid-cols-4 gap-2 sm:grid-cols-7">
        {WEEKDAYS.map((day) => (
          <NumberField
            key={day}
            label={WEEKDAY_LABELS[day]}
            value={minutesToHours(p.budget_minutes[day] ?? 0)}
            min={0}
            max={24}
            step={0.25}
            onCommit={(h) => setDay(day, h)}
          />
        ))}
      </div>
      <p className="mt-1 text-xs text-muted">
        Hours of planned work per day (stored as minutes). The planner fills up to this budget.
      </p>
      <div className="mt-3 grid grid-cols-2 gap-3 sm:max-w-md">
        <NumberField
          label="Daily focus target (min)"
          value={p.daily_focus_target_minutes}
          min={0}
          max={1440}
          step={5}
          hint="Today's focus bar fills to this"
          onCommit={(v) => save({ key: 'daily_focus_target_minutes', value: v })}
        />
        <NumberField
          label="Tier 3 protected (min)"
          value={p.tier3_protected_minutes}
          min={0}
          max={240}
          step={5}
          hint="Brain gym time the planner keeps"
          onCommit={(v) => save({ key: 'tier3_protected_minutes', value: v })}
        />
      </div>
    </Card>
  )
}

function PresetsCard({ p, save }: CardProps) {
  const setPreset = (kind: 'pomodoro' | 'deepwork', field: 'work' | 'break', minutes: number) => {
    const next: Presets = {
      pomodoro: { ...p.presets.pomodoro },
      deepwork: { ...p.presets.deepwork },
    }
    next[kind][field] = minutes
    save({ key: 'presets', value: next })
  }
  const setDefault = (tier: TierKey, value: string) => {
    if (!isPresetKind(value)) return
    const next: Record<TierKey, PresetKind> = { ...p.default_preset_by_tier }
    next[tier] = value
    save({ key: 'default_preset_by_tier', value: next })
  }
  return (
    <Card title="Timer presets">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <NumberField
          label="Pomodoro work (min)"
          value={p.presets.pomodoro.work}
          min={1}
          max={240}
          onCommit={(v) => setPreset('pomodoro', 'work', v)}
        />
        <NumberField
          label="Pomodoro break (min)"
          value={p.presets.pomodoro.break}
          min={0}
          max={60}
          onCommit={(v) => setPreset('pomodoro', 'break', v)}
        />
        <NumberField
          label="Deep work (min)"
          value={p.presets.deepwork.work}
          min={1}
          max={240}
          onCommit={(v) => setPreset('deepwork', 'work', v)}
        />
        <NumberField
          label="Deep work break (min)"
          value={p.presets.deepwork.break}
          min={0}
          max={60}
          onCommit={(v) => setPreset('deepwork', 'break', v)}
        />
      </div>
      <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
        {TIERS.map((t) => (
          <Field key={t.key} label={`Default · ${t.label}`}>
            <Select
              options={PRESET_OPTIONS}
              value={p.default_preset_by_tier[t.key]}
              onChange={(e) => setDefault(t.key, e.target.value)}
            />
          </Field>
        ))}
      </div>
    </Card>
  )
}

function TierWeightsCard({ p, save }: CardProps) {
  const setWeight = (tier: TierKey, weight: number) => {
    const next: Record<TierKey, number> = { ...p.tier_weights }
    next[tier] = weight
    save({ key: 'tier_weights', value: next })
  }
  return (
    <Card title="Tier weights">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {TIERS.map((t) => (
          <NumberField
            key={t.key}
            label={t.label}
            value={p.tier_weights[t.key]}
            min={0}
            max={1}
            step={0.05}
            onCommit={(w) => setWeight(t.key, w)}
          />
        ))}
      </div>
      <p className="mt-2 text-xs text-muted">
        0–1. The planner multiplies a block's priority by its tier weight; Tier 3 is protected by
        its minutes above rather than by weight.
      </p>
    </Card>
  )
}

function MvdCard({ p, save }: CardProps) {
  const mvd = p.minimum_viable_day
  const setMvd = (patch: Partial<MinimumViableDay>) =>
    save({ key: 'minimum_viable_day', value: { ...mvd, ...patch } })
  return (
    <Card
      title="Minimum viable day"
      action={<span className="text-xs text-muted">{mvdSummary(mvd)}</span>}
    >
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {QUESTION_KINDS.map((kind) => (
          <NumberField
            key={kind}
            label={QUESTION_KIND_LABELS[kind]}
            value={mvd.questions[kind] ?? 0}
            min={0}
            max={50}
            hint="questions · 0 = not required"
            onCommit={(n) => setMvd({ questions: withQuestionCount(mvd.questions, kind, n) })}
          />
        ))}
        <NumberField
          label="Focus minutes"
          value={mvd.focus_minutes}
          min={0}
          max={600}
          step={5}
          hint="0 = not required"
          onCommit={(n) => setMvd({ focus_minutes: n })}
        />
        <Labelled label="Habits">
          <Segmented
            options={HABITS_OPTIONS}
            value={mvd.habits_all ? 'all' : 'none'}
            onChange={(v) => setMvd({ habits_all: v === 'all' })}
          />
        </Labelled>
        <NumberField
          label="Applications / day"
          value={p.applications_per_day}
          min={0}
          max={20}
          hint="quota for the draft generator · 0 = none"
          onCommit={(n) => save({ key: 'applications_per_day', value: n })}
        />
      </div>
      <p className="mt-2 text-xs text-muted">
        The fallback plan for bad days (BRIEF §3.6): hitting it keeps the streak alive.
      </p>
    </Card>
  )
}

function LearningTracksCard() {
  return (
    <Card title="Learning tracks">
      <LearningTracksEditor />
    </Card>
  )
}

function StatsCard({ p, save }: CardProps) {
  return (
    <Card title="Stats attributes">
      <p className="mb-3 text-xs text-muted">
        Each attribute is a weighted mean of its sources; an attribute with no data shows as 'no
        data', never 0. Between 3 and 10 must be active.
      </p>
      <Labelled label="Automatic snapshots">
        <label className="flex items-center gap-2 text-sm pointer-coarse:min-h-11">
          <input
            type="checkbox"
            checked={p.stats_snapshot_on_tutor_session}
            onChange={(e) =>
              save({ key: 'stats_snapshot_on_tutor_session', value: e.target.checked })
            }
          />
          Snapshot the stats radar when a tutor session ends
        </label>
      </Labelled>
      <div className="mt-4">
        <StatsAttributesEditor />
      </div>
    </Card>
  )
}

function AppearanceCard({ p, save }: CardProps) {
  const setTheme = (next: Theme) => {
    if (next === p.theme) return
    applyTheme(next)
    save({ key: 'theme', value: next }, () => applyTheme(p.theme))
  }
  return (
    <Card title="Appearance">
      <Labelled label="Theme" hint="Applies immediately and is remembered for the next launch.">
        <Segmented options={THEME_OPTIONS} value={p.theme} onChange={setTheme} />
      </Labelled>
    </Card>
  )
}

function AboutCard() {
  const health = useHealth()
  const modules = useModules()
  const h = health.data
  return (
    <Card title="About">
      <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm sm:grid-cols-4">
        <Stat label="Version" value={h?.version} />
        <Stat label="Environment" value={h?.env} />
        <Stat label="LLM provider" value={h?.llm_provider} />
        <Stat label="Day key" value={h?.day_key} />
      </dl>
      {health.isError ? <p className="mt-2 text-xs text-bad">Server unreachable.</p> : null}
      <h3 className="mt-4 mb-1 text-xs font-medium text-muted">Modules</h3>
      {modules.isError ? (
        <p className="text-xs text-bad">Could not load module list.</p>
      ) : (
        <ul className="grid grid-cols-2 gap-x-6 gap-y-0.5 text-sm sm:grid-cols-3">
          {(modules.data ?? []).map((m) => (
            <li key={m.name} className="flex items-center justify-between">
              <span>
                {m.name} <span className="text-xs text-muted">{m.milestone}</span>
              </span>
              <span className={m.implemented ? 'text-ok' : 'text-muted'}>
                {m.implemented ? 'ready' : 'planned'}
              </span>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-4 text-xs text-muted">
        <a
          className="text-accent hover:underline"
          href="/api/docs"
          target="_blank"
          rel="noreferrer"
        >
          API docs
        </a>{' '}
        · Data lives in <code className="font-mono">data/focusos.db</code>; backups in{' '}
        <code className="font-mono">data/backups</code> (last 14).
      </p>
    </Card>
  )
}

function Stat({ label, value }: { label: string; value?: string }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="font-medium">{value ?? '…'}</dd>
    </div>
  )
}
