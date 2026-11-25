import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { Button, Input, Select, useToast, type SelectOption } from '@/components/ui'
import { useLearningTracks, type TrackOut } from '@/features/tutor'
import { useTracks, type Track } from '@/features/tracks'
import { useAttributes, useCreateAttribute, useDeleteAttribute, useUpdateAttribute } from './api'
import { errorText } from './errors'
import { KEY_PATTERN, normalizeSource, slugKey, type SourceDraft } from './stats'
import { type StatAttributeOut, type StatSourceKind, type StatSourceOut } from './types'

const KIND_OPTIONS: SelectOption[] = [
  { value: 'tutor_track', label: 'Learning track' },
  { value: 'track_practice', label: 'Track practice' },
  { value: 'track_progress', label: 'Track progress' },
  { value: 'self_rating', label: 'Self rating' },
]
const CONFIRM_MS = 2000

function toDraft(s: StatSourceOut): SourceDraft {
  return {
    kind: s.kind,
    ref: s.ref,
    topic_prefix: s.topic_prefix,
    exclude_prefix: s.exclude_prefix,
    window_days: s.window_days,
    weight: s.weight,
    fallback: s.fallback,
    value: s.value,
    value_day: s.value_day,
  }
}

function newSource(
  kind: StatSourceKind,
  tracks: readonly Track[],
  learningTracks: readonly TrackOut[],
): SourceDraft {
  const ref =
    kind === 'tutor_track'
      ? (learningTracks[0]?.slug ?? null)
      : kind === 'self_rating'
        ? null
        : (tracks[0]?.key ?? null)
  return {
    kind,
    ref,
    topic_prefix: null,
    exclude_prefix: null,
    window_days: null,
    weight: 1,
    fallback: false,
    value: kind === 'self_rating' ? 50 : null,
    value_day: null,
  }
}

/** Number input that keeps its own text while typing and reports only valid numbers. */
function NumInput({
  value,
  onValid,
  min,
  max,
  step,
  allowEmpty = false,
  label,
  placeholder,
  className = 'w-full',
}: {
  value: number | null
  onValid: (n: number | null) => void
  min: number
  max: number
  step: number
  allowEmpty?: boolean
  label: string
  placeholder?: string
  className?: string
}) {
  const [text, setText] = useState(value === null ? '' : String(value))
  return (
    <Input
      type="number"
      aria-label={label}
      title={label}
      min={min}
      max={max}
      step={step}
      className={className}
      placeholder={placeholder}
      value={text}
      onChange={(e) => {
        setText(e.target.value)
        if (e.target.value === '' && allowEmpty) return onValid(null)
        const n = Number(e.target.value)
        if (e.target.value !== '' && Number.isFinite(n)) onValid(n)
      }}
    />
  )
}

function SourceRow({
  source,
  tracks,
  learningTracks,
  onChange,
  onRemove,
}: {
  source: SourceDraft
  tracks: readonly Track[]
  learningTracks: readonly TrackOut[]
  onChange: (next: SourceDraft) => void
  onRemove: () => void
}) {
  const trackOptions: SelectOption[] = tracks.map((t) => ({ value: t.key, label: t.name }))
  // A ref that is no longer a track (deleted) stays selectable so the draft is not silently changed.
  if (source.ref && source.kind !== 'tutor_track' && !tracks.some((t) => t.key === source.ref)) {
    trackOptions.push({ value: source.ref, label: `${source.ref} (unknown)` })
  }
  const learningOptions: SelectOption[] = learningTracks.map((t) => ({
    value: t.slug,
    label: t.status === 'archived' ? `${t.name} (archived)` : t.name,
  }))
  if (
    source.kind === 'tutor_track' &&
    source.ref &&
    !learningTracks.some((t) => t.slug === source.ref)
  ) {
    learningOptions.push({ value: source.ref, label: `${source.ref} (unknown)` })
  }
  const set = (patch: Partial<SourceDraft>) => onChange({ ...source, ...patch })
  const tracked = source.kind === 'track_practice' || source.kind === 'track_progress'
  return (
    <div className="grid grid-cols-2 items-end gap-2 min-[900px]:grid-cols-[9rem_10rem_minmax(0,1fr)_5rem_auto_auto]">
      <Lbl text="Kind">
        <Select
          aria-label="Source kind"
          options={KIND_OPTIONS}
          value={source.kind}
          onChange={(e) => {
            const kind = e.target.value as StatSourceKind
            onChange({
              ...newSource(kind, tracks, learningTracks),
              weight: source.weight,
              fallback: source.fallback,
            })
          }}
        />
      </Lbl>
      {source.kind === 'tutor_track' ? (
        <Lbl text="Learning track">
          <Select
            aria-label="Learning track"
            options={learningOptions}
            placeholder="Learning track…"
            value={source.ref ?? ''}
            onChange={(e) => set({ ref: e.target.value || null })}
          />
        </Lbl>
      ) : null}
      {tracked ? (
        <Lbl text="Track">
          <Select
            aria-label="Track"
            options={trackOptions}
            placeholder="Track…"
            value={source.ref ?? ''}
            onChange={(e) => set({ ref: e.target.value || null })}
          />
        </Lbl>
      ) : null}
      {source.kind === 'self_rating' ? <div className="hidden min-[900px]:block" /> : null}
      <div className="col-span-2 grid grid-cols-2 items-end gap-2 min-[900px]:col-span-1">
        {source.kind === 'track_practice' ? (
          <Lbl text="Window (days)">
            <NumInput
              label="Window (days)"
              placeholder="90"
              value={source.window_days}
              min={1}
              max={3650}
              step={1}
              allowEmpty
              onValid={(n) => set({ window_days: n })}
            />
          </Lbl>
        ) : null}
        {source.kind === 'self_rating' ? (
          <>
            <Lbl text="Value (0–100)">
              <NumInput
                label="Self rating (0–100)"
                placeholder="0–100"
                value={source.value}
                min={0}
                max={100}
                step={1}
                allowEmpty
                onValid={(n) => set({ value: n })}
              />
            </Lbl>
            <span className="pb-2 text-xs text-muted">
              {source.value_day ? `set ${source.value_day}` : 'no date yet'}
            </span>
          </>
        ) : null}
      </div>
      <Lbl text="Weight">
        <NumInput
          label="Weight (0.1–10)"
          placeholder="1.0"
          value={source.weight}
          min={0.1}
          max={10}
          step={0.1}
          onValid={(n) => n !== null && set({ weight: n })}
        />
      </Lbl>
      <label className="flex items-center gap-1 pb-2 text-xs text-muted">
        <input
          type="checkbox"
          checked={source.fallback}
          onChange={(e) => set({ fallback: e.target.checked })}
        />
        fallback
      </label>
      <Button type="button" variant="danger" className="px-2 py-1" onClick={onRemove}>
        ×
      </Button>
    </div>
  )
}

function Lbl({ text, children }: { text: string; children: ReactNode }) {
  return (
    <div>
      <span className="mb-1 block text-xs font-medium text-muted">{text}</span>
      {children}
    </div>
  )
}

function AttributeRow({
  attr,
  index,
  count,
  tracks,
  onMove,
  busy,
}: {
  attr: StatAttributeOut
  index: number
  count: number
  tracks: readonly Track[]
  onMove: (from: number, to: number) => void
  busy: boolean
}) {
  const learning = useLearningTracks(true)
  const learningTracks = learning.data ?? []
  const [name, setName] = useState(attr.name)
  const [active, setActive] = useState(attr.active)
  const [sources, setSources] = useState<SourceDraft[]>(() => attr.sources.map(toDraft))
  const [error, setError] = useState<string | null>(null)
  const [armed, setArmed] = useState(false)
  const armTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const update = useUpdateAttribute()
  const del = useDeleteAttribute()
  const { toast } = useToast()

  useEffect(
    () => () => {
      if (armTimer.current) clearTimeout(armTimer.current)
    },
    [],
  )

  const save = () => {
    if (!name.trim()) return setError('Name is required')
    setError(null)
    update.mutate(
      {
        key: attr.key,
        body: {
          name: name.trim(),
          sort_order: attr.sort_order,
          active,
          sources: sources.map(normalizeSource),
        },
      },
      {
        onSuccess: () => toast(`Saved ${name.trim()}`, 'ok'),
        onError: (err) => setError(errorText(err)),
      },
    )
  }

  const remove = () => {
    if (!armed) {
      setArmed(true)
      armTimer.current = setTimeout(() => setArmed(false), CONFIRM_MS)
      return
    }
    if (armTimer.current) clearTimeout(armTimer.current)
    setArmed(false)
    setError(null)
    del.mutate(attr.key, {
      onSuccess: () => toast(`Deleted ${attr.name}`, 'ok'),
      onError: (err) => setError(errorText(err)),
    })
  }

  // Enter in any text/number field saves the attribute.
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key !== 'Enter' || !(e.target instanceof HTMLInputElement)) return
    if (e.target.type === 'checkbox') return
    e.preventDefault()
    save()
  }

  const dirty =
    name !== attr.name ||
    active !== attr.active ||
    JSON.stringify(sources.map(normalizeSource)) !==
      JSON.stringify(attr.sources.map((s) => normalizeSource(toDraft(s))))

  return (
    <div
      onKeyDown={onKeyDown}
      className={`space-y-1.5 rounded-md border border-border p-2.5 ${active ? '' : 'opacity-70'}`}
    >
      <div className="flex flex-wrap items-center gap-1.5 min-[900px]:flex-nowrap">
        <Button
          type="button"
          className="px-2 py-1"
          aria-label="Move up"
          disabled={index === 0 || busy}
          onClick={() => onMove(index, index - 1)}
        >
          ↑
        </Button>
        <Button
          type="button"
          className="px-2 py-1"
          aria-label="Move down"
          disabled={index === count - 1 || busy}
          onClick={() => onMove(index, index + 1)}
        >
          ↓
        </Button>
        <Input
          className="min-w-0 flex-1"
          aria-label="Attribute name"
          value={name}
          maxLength={80}
          onChange={(e) => setName(e.target.value)}
        />
        <code className="font-mono text-xs text-muted">{attr.key}</code>
        <label className="flex items-center gap-1 text-xs text-muted">
          <input type="checkbox" checked={active} onChange={(e) => setActive(e.target.checked)} />
          active
        </label>
        <span className="ml-auto flex items-center gap-1.5">
          <Button
            type="button"
            variant="primary"
            disabled={update.isPending || !dirty}
            onClick={save}
          >
            Save
          </Button>
          <Button type="button" variant="danger" disabled={del.isPending} onClick={remove}>
            {armed ? 'Click again to delete' : 'Delete'}
          </Button>
        </span>
      </div>
      {sources.map((s, i) => (
        <SourceRow
          key={i}
          source={s}
          tracks={tracks}
          learningTracks={learningTracks}
          onChange={(next) => setSources((cur) => cur.map((c, j) => (j === i ? next : c)))}
          onRemove={() => setSources((cur) => cur.filter((_, j) => j !== i))}
        />
      ))}
      <div className="flex items-center gap-2">
        <Button
          type="button"
          className="px-2 py-1 text-xs"
          onClick={() =>
            setSources((cur) => [...cur, newSource('tutor_track', tracks, learningTracks)])
          }
        >
          + source
        </Button>
        {sources.length === 0 ? (
          <span className="text-xs text-muted">
            No sources: this attribute will show “no data”.
          </span>
        ) : null}
      </div>
      {error ? <p className="text-xs text-bad">{error}</p> : null}
    </div>
  )
}

function AddAttribute({ nextOrder }: { nextOrder: number }) {
  const [name, setName] = useState('')
  const [key, setKey] = useState('')
  const [keyEdited, setKeyEdited] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const create = useCreateAttribute()
  const { toast } = useToast()

  const submit = () => {
    const k = key.trim()
    if (!name.trim()) return setError('Name is required')
    if (!KEY_PATTERN.test(k)) return setError('Key: 1–40 chars of a–z, 0–9 and _')
    setError(null)
    create.mutate(
      { key: k, name: name.trim(), sort_order: nextOrder, active: true, sources: [] },
      {
        onSuccess: () => {
          toast(`Added ${name.trim()}`, 'ok')
          setName('')
          setKey('')
          setKeyEdited(false)
        },
        onError: (err) => setError(errorText(err)),
      },
    )
  }
  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') {
      e.preventDefault()
      submit()
    }
  }
  return (
    <div className="space-y-1">
      <div className="flex flex-wrap items-center gap-1.5">
        <Input
          className="w-52"
          aria-label="New attribute name"
          placeholder="New attribute name"
          value={name}
          maxLength={80}
          onKeyDown={onKeyDown}
          onChange={(e) => {
            setName(e.target.value)
            if (!keyEdited) setKey(slugKey(e.target.value))
          }}
        />
        <Input
          className="w-44 font-mono"
          aria-label="New attribute key"
          placeholder="key"
          value={key}
          maxLength={40}
          onKeyDown={onKeyDown}
          onChange={(e) => {
            setKey(e.target.value)
            setKeyEdited(true)
          }}
        />
        <Button type="button" disabled={create.isPending} onClick={submit}>
          Add attribute
        </Button>
      </div>
      {error ? <p className="text-xs text-bad">{error}</p> : null}
    </div>
  )
}

export function StatsAttributesEditor() {
  const attrs = useAttributes(true)
  const tracks = useTracks()
  const update = useUpdateAttribute()
  const { toastError } = useToast()

  if (attrs.isError) return <p className="text-sm text-bad">Could not load attributes.</p>
  if (!attrs.data) return <p className="text-sm text-muted">Loading attributes…</p>

  const list = [...attrs.data].sort((a, b) => a.sort_order - b.sort_order || a.id - b.id)
  const trackList = tracks.data ?? []

  /** Swap two neighbours: both get an explicit sort_order (their new index) and are PUT. */
  const move = (from: number, to: number) => {
    const a = list[from]
    const b = list[to]
    const put = (attr: StatAttributeOut, order: number) =>
      update.mutateAsync({
        key: attr.key,
        body: {
          name: attr.name,
          sort_order: order,
          active: attr.active,
          sources: attr.sources.map((s) => normalizeSource(toDraft(s))),
        },
      })
    void Promise.all([put(a, to), put(b, from)]).catch((err: unknown) =>
      toastError(err, 'Could not reorder'),
    )
  }

  const nextOrder = list.reduce((m, a) => Math.max(m, a.sort_order), -1) + 1

  return (
    <div className="space-y-2">
      {list.map((attr, i) => (
        <AttributeRow
          key={`${attr.key}-${attr.updated_at}`}
          attr={attr}
          index={i}
          count={list.length}
          tracks={trackList}
          onMove={move}
          busy={update.isPending}
        />
      ))}
      <AddAttribute nextOrder={nextOrder} />
    </div>
  )
}
