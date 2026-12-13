import { Fragment, useState, type KeyboardEvent } from 'react'
import { Button, Card, Dialog, Field, Input, Select, useToast } from '@/components/ui'
import { useCreateTrack, useUpdateTrack } from './api'
import { Bar } from './Bar'
import {
  PRESET_OPTIONS,
  TIER_LABELS,
  formatMinutesVsTarget,
  formatTargetInput,
  groupByTier,
  isPresetKind,
  parseTargetInput,
  tierColorClass,
} from './progress'
import { TrackBadge } from './TrackBadge'
import type { Tier, Track, TrackUpdate } from './types'

const PRESETS = PRESET_OPTIONS.map((o) => ({ value: o.value, label: o.label }))
const TIERS: Array<{ value: string; label: string }> = [1, 2, 3].map((t) => ({
  value: String(t),
  label: `Tier ${t} · ${TIER_LABELS[t as Tier]}`,
}))
const cellInput = 'py-1 text-xs'

/** Priority tracks grouped by tier; weight, weekly target and preset edit inline (PATCH /tracks/{key}). */
export function TracksTable({
  tracks,
  sessionMinutes,
}: {
  tracks: Track[]
  /** finished focus-session minutes this ISO week, by track key */
  sessionMinutes: Map<string, number>
}) {
  const update = useUpdateTrack()
  const { toast } = useToast()
  const [newOpen, setNewOpen] = useState(false)

  const save = (track: Track, patch: TrackUpdate, what: string) =>
    update.mutate(
      { key: track.key, patch },
      { onSuccess: () => toast(`Saved ${track.name} ${what}`, 'ok') },
    )

  return (
    <Card
      title="Priority tracks"
      action={
        <Button className="px-2 py-0.5 text-xs" onClick={() => setNewOpen(true)}>
          New track
        </Button>
      }
    >
      <div className="overflow-x-auto">
        <table className="w-full min-w-[40rem] table-fixed border-collapse text-sm">
          <colgroup>
            <col />
            <col className="w-20" />
            <col className="w-24" />
            <col className="w-56" />
            <col className="w-28" />
            <col className="w-8" />
          </colgroup>
          <thead>
            <tr className="text-left text-[11px] uppercase tracking-wider text-muted">
              <th className="py-1 font-medium">Track</th>
              <th className="py-1 font-medium">Weight</th>
              <th className="py-1 font-medium">Target /wk</th>
              <th className="py-1 font-medium">This week</th>
              <th className="py-1 font-medium">Preset</th>
              <th className="py-1 font-medium" />
            </tr>
          </thead>
          <tbody>
            {groupByTier(tracks).map((g) => (
              <Fragment key={g.tier}>
                <tr>
                  <td
                    colSpan={6}
                    className={`pt-3 pb-1 text-[11px] font-semibold uppercase tracking-wider ${tierColorClass(g.tier)}`}
                  >
                    Tier {g.tier} · {TIER_LABELS[g.tier]}
                  </td>
                </tr>
                {g.tracks.map((t) => (
                  <TrackRow
                    key={t.key}
                    track={t}
                    weekMinutes={sessionMinutes.get(t.key) ?? 0}
                    onSave={save}
                  />
                ))}
              </Fragment>
            ))}
            {tracks.length === 0 ? (
              <tr>
                <td colSpan={6} className="py-2 text-muted">
                  No tracks. Run <code>make seed</code> or add one.
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs text-muted">
        Weight 0–1 feeds the planner; targets accept h:mm, “4h 30m” or minutes. Edits save on Enter
        or blur. “This week” is finished focus-session time this ISO week (Mon–Sun).
      </p>
      <NewTrackDialog open={newOpen} onClose={() => setNewOpen(false)} />
    </Card>
  )
}

function TrackRow({
  track,
  weekMinutes,
  onSave,
}: {
  track: Track
  weekMinutes: number
  onSave: (track: Track, patch: TrackUpdate, what: string) => void
}) {
  const weekPct =
    track.weekly_target_minutes > 0 ? (weekMinutes / track.weekly_target_minutes) * 100 : 0
  return (
    <tr className="border-t border-border/60 align-middle">
      <td className="py-1 pr-2">
        <TrackBadge trackKey={track.key} tracks={[track]} className="max-w-full text-sm" />
        {track.description ? (
          <div className="truncate pl-3.5 text-[11px] text-muted" title={track.description}>
            {track.description}
          </div>
        ) : null}
      </td>
      <td className="py-1 pr-2">
        <NumberCell
          key={track.weight}
          value={track.weight}
          min={0}
          max={1}
          step={0.1}
          onCommit={(v) => onSave(track, { weight: v }, `weight → ${v}`)}
        />
      </td>
      <td className="py-1 pr-2">
        <TargetCell
          key={track.weekly_target_minutes}
          minutes={track.weekly_target_minutes}
          onCommit={(m) =>
            onSave(track, { weekly_target_minutes: m }, `target → ${formatTargetInput(m)}`)
          }
        />
      </td>
      <td className="py-1 pr-3">
        <div className="flex items-center gap-2">
          <Bar pct={weekPct} tone={weekPct >= 100 ? 'ok' : 'accent'} className="w-16 shrink-0" />
          <span className="truncate font-mono text-xs text-muted">
            {formatMinutesVsTarget(weekMinutes, track.weekly_target_minutes)}
          </span>
        </div>
      </td>
      <td className="py-1 pr-2">
        <Select
          aria-label={`${track.name} default preset`}
          className={cellInput}
          value={track.default_preset}
          options={PRESETS}
          onChange={(e) => {
            const v = e.target.value
            if (isPresetKind(v) && v !== track.default_preset)
              onSave(track, { default_preset: v }, `preset → ${v}`)
          }}
        />
      </td>
      <td className="py-1 text-center">
        {track.url ? (
          <a
            href={track.url}
            target="_blank"
            rel="noopener noreferrer"
            className="text-muted hover:text-fg"
            title={track.url}
          >
            ↗
          </a>
        ) : null}
      </td>
    </tr>
  )
}

/** Uncontrolled number input: commits on Enter/blur when valid and changed, Esc restores. */
function NumberCell({
  value,
  min,
  max,
  step,
  onCommit,
}: {
  value: number
  min: number
  max: number
  step: number
  onCommit: (value: number) => void
}) {
  const commit = (el: HTMLInputElement) => {
    const n = Number(el.value)
    if (el.value.trim() === '' || !Number.isFinite(n) || n < min || n > max) {
      el.value = String(value)
      return
    }
    const rounded = Math.round(n * 1000) / 1000
    if (rounded !== value) onCommit(rounded)
  }
  return (
    <Input
      type="number"
      inputMode="decimal"
      defaultValue={value}
      min={min}
      max={max}
      step={step}
      className={`${cellInput} text-right`}
      onBlur={(e) => commit(e.currentTarget)}
      onKeyDown={(e) => editKeys(e, () => String(value))}
    />
  )
}

/** Uncontrolled "h:mm | 4h 30m | 270" input storing minutes. */
function TargetCell({ minutes, onCommit }: { minutes: number; onCommit: (m: number) => void }) {
  const commit = (el: HTMLInputElement) => {
    const parsed = parseTargetInput(el.value)
    if (parsed === null) {
      el.value = formatTargetInput(minutes)
      return
    }
    if (parsed !== minutes) onCommit(parsed)
  }
  return (
    <Input
      type="text"
      inputMode="numeric"
      defaultValue={formatTargetInput(minutes)}
      placeholder="h:mm"
      className={`${cellInput} font-mono`}
      onBlur={(e) => commit(e.currentTarget)}
      onKeyDown={(e) => editKeys(e, () => formatTargetInput(minutes))}
    />
  )
}

function editKeys(e: KeyboardEvent<HTMLInputElement>, reset: () => string) {
  if (e.key === 'Enter') {
    e.preventDefault()
    e.currentTarget.blur()
  } else if (e.key === 'Escape') {
    e.currentTarget.value = reset()
    e.currentTarget.blur()
  }
}

function NewTrackDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  return (
    <Dialog open={open} onClose={onClose} title="New track">
      <NewTrackForm onClose={onClose} />
    </Dialog>
  )
}

function NewTrackForm({ onClose }: { onClose: () => void }) {
  const [key, setKey] = useState('')
  const [name, setName] = useState('')
  const [tier, setTier] = useState<Tier>(2)
  const [weightText, setWeightText] = useState('0.5')
  const [targetText, setTargetText] = useState('2:00')
  const [url, setUrl] = useState('')
  const { toast } = useToast()
  const create = useCreateTrack()

  const keyOk = /^[a-z0-9_]+$/.test(key)
  const weight = Number(weightText)
  const target = parseTargetInput(targetText)
  const valid =
    keyOk &&
    name.trim().length > 0 &&
    Number.isFinite(weight) &&
    weight >= 0 &&
    weight <= 1 &&
    target !== null

  function submit() {
    if (create.isPending || !valid || target === null) return
    create.mutate(
      {
        key,
        name: name.trim(),
        tier,
        weight,
        weekly_target_minutes: target,
        url: url.trim() === '' ? null : url.trim(),
      },
      {
        onSuccess: (out) => {
          toast(`Created track “${out.name}”`, 'ok')
          onClose()
        },
      },
    )
  }

  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
    >
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <Field label="Name">
          <Input
            autoFocus
            maxLength={120}
            value={name}
            onChange={(e) => {
              setName(e.target.value)
              if (!keyTouched(key, name))
                setKey(
                  e.target.value
                    .toLowerCase()
                    .replace(/[^a-z0-9]+/g, '_')
                    .replace(/^_|_$/g, ''),
                )
            }}
          />
        </Field>
        <Field
          label="Key"
          hint="a–z, 0–9, _ · used by every module"
          error={key && !keyOk ? 'invalid' : null}
        >
          <Input
            className="font-mono"
            maxLength={40}
            value={key}
            onChange={(e) => setKey(e.target.value)}
          />
        </Field>
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Field label="Tier">
          <Select
            value={String(tier)}
            options={TIERS}
            onChange={(e) => {
              const t = Number(e.target.value)
              if (t === 1 || t === 2 || t === 3) setTier(t)
            }}
          />
        </Field>
        <Field label="Weight 0–1">
          <Input
            type="number"
            inputMode="decimal"
            min={0}
            max={1}
            step={0.1}
            value={weightText}
            onChange={(e) => setWeightText(e.target.value)}
          />
        </Field>
        <Field label="Target /wk" error={target === null ? 'h:mm or minutes' : null}>
          <Input
            className="font-mono"
            value={targetText}
            onChange={(e) => setTargetText(e.target.value)}
            placeholder="h:mm"
          />
        </Field>
      </div>
      <Field label="URL">
        <Input
          type="url"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="optional · https://…"
        />
      </Field>
      <div className="flex justify-end gap-2 pt-1">
        <Button type="button" onClick={onClose}>
          Cancel
        </Button>
        <Button
          type="submit"
          variant="primary"
          disabled={create.isPending || !valid}
          hotkey="enter"
        >
          Create
        </Button>
      </div>
    </form>
  )
}

/** The key auto-follows the name until it stops matching the slug of the previous name. */
function keyTouched(key: string, previousName: string): boolean {
  const slug = previousName
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_|_$/g, '')
  return key !== slug
}
