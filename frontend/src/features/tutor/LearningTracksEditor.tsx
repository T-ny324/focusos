import { useState, type KeyboardEvent } from 'react'
import { Button, Input, Select, useToast, type SelectOption } from '@/components/ui'
import { useTracks } from '@/features/tracks'
import {
  useArchiveTopic,
  useArchiveTrack,
  useCreateTopic,
  useCreateTrack,
  useLearningTracks,
  useMoveTopic,
  useRestoreTopic,
  useRestoreTrack,
  useTopics,
  useUpdateTopic,
  useUpdateTrack,
} from './api'
import {
  TARGET_LEVELS,
  groupTopicsByTrack,
  parseWeight,
  splitByStatus,
  swapOrder,
} from './progress'
import type { TopicOut, TrackCreate, TrackOut, TrackUpdate } from './types'

const LEVEL_OPTIONS: SelectOption[] = TARGET_LEVELS.map((l) => ({
  value: String(l),
  label: `L${l}`,
}))

interface Draft {
  name: string
  description: string
  weight: string
  target: string
  plan: string
}

const EMPTY: Draft = { name: '', description: '', weight: '1', target: '4', plan: '' }

function toDraft(t: TrackOut): Draft {
  return {
    name: t.name,
    description: t.description ?? '',
    weight: String(t.weight),
    target: String(t.target_level),
    plan: t.plan_track_key ?? '',
  }
}

function onKeys(save: () => void, cancel?: () => void) {
  return (e: KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      save()
    } else if (e.key === 'Escape' && cancel) {
      e.preventDefault()
      cancel()
    }
  }
}

function DraftForm({
  draft,
  onChange,
  planOptions,
  onSave,
  onCancel,
  saveLabel,
  busy,
  error,
}: {
  draft: Draft
  onChange: (d: Draft) => void
  planOptions: SelectOption[]
  onSave: () => void
  onCancel?: () => void
  saveLabel: string
  busy: boolean
  error: string | null
}) {
  const set = (patch: Partial<Draft>) => onChange({ ...draft, ...patch })
  const keys = onKeys(onSave, onCancel)
  return (
    <div className="space-y-2" onKeyDown={keys}>
      <div className="grid grid-cols-2 gap-2 min-[900px]:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)_5rem_5rem_10rem]">
        <Input
          aria-label="Track name"
          placeholder="Name"
          autoFocus
          value={draft.name}
          onChange={(e) => set({ name: e.target.value })}
        />
        <Input
          aria-label="Description"
          placeholder="Description (optional)"
          value={draft.description}
          onChange={(e) => set({ description: e.target.value })}
        />
        <Input
          aria-label="Weight"
          title="Weight (share of overall progress, above 0)"
          type="number"
          placeholder="Weight"
          min={0}
          step="any"
          value={draft.weight}
          onChange={(e) => set({ weight: e.target.value })}
        />
        <Select
          aria-label="Target level"
          title="Level that counts as 100 % for a topic"
          options={LEVEL_OPTIONS}
          value={draft.target}
          onChange={(e) => set({ target: e.target.value })}
        />
        <Select
          aria-label="Plan track"
          title="Plan track day plans file this work under"
          options={[{ value: '', label: '— none —' }, ...planOptions]}
          value={draft.plan}
          onChange={(e) => set({ plan: e.target.value })}
        />
      </div>
      {error ? <p className="text-xs text-bad">{error}</p> : null}
      <div className="flex flex-wrap gap-2">
        <Button variant="primary" disabled={busy} onClick={onSave}>
          {saveLabel}
        </Button>
        {onCancel ? <Button onClick={onCancel}>Cancel</Button> : null}
        <span className="self-center text-xs text-muted pointer-coarse:hidden">
          Enter saves, Esc cancels
        </span>
      </div>
    </div>
  )
}

/** Validate a draft; returns the body fields or an error string. */
function readDraft(
  d: Draft,
): { body: TrackCreate & TrackUpdate; error?: undefined } | { body?: undefined; error: string } {
  const name = d.name.trim()
  if (!name) return { error: 'Name is required.' }
  const w = parseWeight(d.weight)
  if (!w.ok) return { error: w.error }
  return {
    body: {
      name,
      description: d.description.trim() || null,
      weight: w.value,
      target_level: Number(d.target),
      plan_track_key: d.plan || null,
    },
  }
}

function TopicRow({ topic, moveTargets }: { topic: TopicOut; moveTargets: SelectOption[] }) {
  const { toastError } = useToast()
  const update = useUpdateTopic()
  const move = useMoveTopic()
  const archive = useArchiveTopic()
  const restore = useRestoreTopic()
  const [editing, setEditing] = useState(false)
  const [name, setName] = useState(topic.name)
  // `archived` covers both the topic's own flag and its track; only the former is restorable here.
  const trackArchived = topic.archived && topic.active

  const save = () => {
    const next = name.trim()
    if (!next || next === topic.name) return setEditing(false)
    update.mutate(
      { id: topic.id, body: { name: next } },
      { onSuccess: () => setEditing(false), onError: (e) => toastError(e) },
    )
  }

  return (
    <li
      className={`flex flex-wrap items-center gap-2 text-sm ${topic.archived ? 'opacity-50' : ''}`}
    >
      {editing ? (
        <Input
          aria-label="Topic name"
          autoFocus
          className="max-w-xs"
          value={name}
          onChange={(e) => setName(e.target.value)}
          onKeyDown={onKeys(save, () => {
            setName(topic.name)
            setEditing(false)
          })}
        />
      ) : (
        <button
          type="button"
          className="text-left hover:underline disabled:no-underline pointer-coarse:py-2"
          title="Rename"
          disabled={topic.archived}
          onClick={() => setEditing(true)}
        >
          {topic.name}
        </button>
      )}
      <span className="ml-auto flex flex-wrap items-center justify-end gap-2">
        {!topic.active ? (
          <Button
            disabled={restore.isPending || trackArchived}
            title={trackArchived ? 'Restore the track first' : undefined}
            onClick={() => restore.mutate(topic.id, { onError: (e) => toastError(e) })}
          >
            Restore
          </Button>
        ) : trackArchived ? (
          <span className="text-xs text-muted">track archived</span>
        ) : (
          <>
            <Select
              aria-label={`Move ${topic.name} to another track`}
              className="w-40"
              placeholder="Move to…"
              options={moveTargets}
              value=""
              onChange={(e) => {
                if (e.target.value) {
                  move.mutate(
                    { id: topic.id, track: e.target.value },
                    { onError: (er) => toastError(er) },
                  )
                }
              }}
            />
            <Button
              disabled={archive.isPending}
              onClick={() => archive.mutate(topic.id, { onError: (e) => toastError(e) })}
            >
              Archive
            </Button>
          </>
        )}
      </span>
    </li>
  )
}

function TopicsPanel({
  track,
  topics,
  allActive,
}: {
  track: TrackOut
  topics: TopicOut[]
  allActive: TrackOut[]
}) {
  const { toastError } = useToast()
  const create = useCreateTopic()
  const [name, setName] = useState('')
  const moveTargets = allActive
    .filter((t) => t.slug !== track.slug)
    .map((t) => ({ value: t.slug, label: t.name }))

  const add = () => {
    const n = name.trim()
    if (!n) return
    create.mutate(
      { track: track.slug, name: n },
      { onSuccess: () => setName(''), onError: (e) => toastError(e) },
    )
  }

  return (
    <div className="mt-2 space-y-2 border-t border-border/60 pt-2">
      {topics.length === 0 ? (
        <p className="text-xs text-muted">No topics yet.</p>
      ) : (
        <ul className="space-y-1">
          {topics.map((t) => (
            <TopicRow key={t.id} topic={t} moveTargets={moveTargets} />
          ))}
        </ul>
      )}
      {track.status === 'active' ? (
        <Input
          aria-label={`Add topic to ${track.name}`}
          placeholder="Add a topic"
          className="max-w-xs"
          value={name}
          disabled={create.isPending}
          onChange={(e) => setName(e.target.value)}
          onKeyDown={onKeys(add, () => setName(''))}
        />
      ) : null}
    </div>
  )
}

function TrackItem({
  track,
  topics,
  allActive,
  planOptions,
  index,
  count,
  onSwap,
}: {
  track: TrackOut
  topics: TopicOut[]
  allActive: TrackOut[]
  planOptions: SelectOption[]
  index: number
  count: number
  onSwap: (index: number, dir: -1 | 1) => void
}) {
  const { toastError } = useToast()
  const update = useUpdateTrack()
  const archive = useArchiveTrack()
  const restore = useRestoreTrack()
  const [editing, setEditing] = useState(false)
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState<Draft>(() => toDraft(track))
  const [error, setError] = useState<string | null>(null)
  const archived = track.status === 'archived'

  const save = () => {
    const r = readDraft(draft)
    if (!r.body) return setError(r.error ?? 'Invalid input.')
    setError(null)
    update.mutate(
      { slug: track.slug, body: r.body },
      { onSuccess: () => setEditing(false), onError: (e) => toastError(e) },
    )
  }
  const cancel = () => {
    setDraft(toDraft(track))
    setError(null)
    setEditing(false)
  }

  return (
    <li className={`rounded-md border border-border/60 p-2 ${archived ? 'opacity-70' : ''}`}>
      {editing ? (
        <DraftForm
          draft={draft}
          onChange={setDraft}
          planOptions={planOptions}
          onSave={save}
          onCancel={cancel}
          saveLabel="Save"
          busy={update.isPending}
          error={error}
        />
      ) : (
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            aria-expanded={open}
            className="text-sm font-medium hover:underline pointer-coarse:py-2"
            onClick={() => setOpen((o) => !o)}
          >
            {open ? '▾' : '▸'} {track.name}
          </button>
          <span className="text-xs text-muted">
            weight {track.weight} · target L{track.target_level} · {track.topics_active} topics
            {track.plan_track_key ? ` · plan: ${track.plan_track_key}` : ''}
          </span>
          <span className="ml-auto flex flex-wrap items-center justify-end gap-1">
            {!archived ? (
              <>
                <Button
                  aria-label="Move up"
                  disabled={index === 0}
                  onClick={() => onSwap(index, -1)}
                >
                  ▲
                </Button>
                <Button
                  aria-label="Move down"
                  disabled={index === count - 1}
                  onClick={() => onSwap(index, 1)}
                >
                  ▼
                </Button>
                <Button onClick={() => setEditing(true)}>Edit</Button>
                <Button
                  disabled={archive.isPending}
                  onClick={() => archive.mutate(track.slug, { onError: (e) => toastError(e) })}
                >
                  Archive
                </Button>
              </>
            ) : (
              <Button
                disabled={restore.isPending}
                onClick={() => restore.mutate(track.slug, { onError: (e) => toastError(e) })}
              >
                Restore
              </Button>
            )}
          </span>
          {track.description ? (
            <p className="basis-full text-xs text-muted">{track.description}</p>
          ) : null}
        </div>
      )}
      {open && !editing ? (
        <TopicsPanel track={track} topics={topics} allActive={allActive} />
      ) : null}
    </li>
  )
}

export function LearningTracksEditor() {
  const tracksQ = useLearningTracks(true)
  const topicsQ = useTopics(null, true)
  const planQ = useTracks()
  const { toastError } = useToast()
  const create = useCreateTrack()
  const update = useUpdateTrack()
  const [draft, setDraft] = useState<Draft>(EMPTY)
  const [error, setError] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)
  const [showArchived, setShowArchived] = useState(false)

  const planOptions: SelectOption[] = (planQ.data ?? []).map((t) => ({
    value: t.key,
    label: t.name,
  }))
  const { active, archived } = splitByStatus(tracksQ.data ?? [])
  const byTrack = groupTopicsByTrack(topicsQ.data ?? [])

  const add = () => {
    const r = readDraft(draft)
    if (!r.body) return setError(r.error ?? 'Invalid input.')
    setError(null)
    create.mutate(r.body, {
      onSuccess: () => {
        setDraft(EMPTY)
        setAdding(false)
      },
      onError: (e) => toastError(e),
    })
  }

  const swap = (index: number, dir: -1 | 1) => {
    for (const u of swapOrder(active, index, dir)) {
      update.mutate(
        { slug: u.slug, body: { sort_order: u.sort_order } },
        { onError: (e) => toastError(e) },
      )
    }
  }

  if (tracksQ.isLoading) return <p className="text-sm text-muted">Loading…</p>
  if (tracksQ.isError) return <p className="text-sm text-bad">Could not load learning tracks.</p>

  const item = (t: TrackOut, i: number, count: number) => (
    <TrackItem
      key={t.id}
      track={t}
      topics={byTrack.get(t.slug) ?? []}
      allActive={active}
      planOptions={planOptions}
      index={i}
      count={count}
      onSwap={swap}
    />
  )

  return (
    <div className="space-y-3">
      <p className="text-xs text-muted">
        Tutor topics belong to a track. A track's progress is the mean of min(1, level / target)
        over its active topics; overall is the weight-weighted mean of active tracks.
      </p>
      {active.length === 0 ? (
        <p className="text-sm text-muted">No active learning tracks.</p>
      ) : (
        <ul className="space-y-2">{active.map((t, i) => item(t, i, active.length))}</ul>
      )}
      {adding ? (
        <DraftForm
          draft={draft}
          onChange={setDraft}
          planOptions={planOptions}
          onSave={add}
          onCancel={() => {
            setDraft(EMPTY)
            setError(null)
            setAdding(false)
          }}
          saveLabel="Add track"
          busy={create.isPending}
          error={error}
        />
      ) : (
        <Button onClick={() => setAdding(true)}>Add track</Button>
      )}
      {archived.length > 0 ? (
        <div>
          <button
            type="button"
            aria-expanded={showArchived}
            onClick={() => setShowArchived((s) => !s)}
            className="text-xs text-muted hover:text-fg pointer-coarse:py-2"
          >
            {showArchived ? '▾' : '▸'} Archived ({archived.length})
          </button>
          {showArchived ? (
            <ul className="mt-2 space-y-2">
              {archived.map((t, i) => item(t, i, archived.length))}
            </ul>
          ) : null}
        </div>
      ) : null}
    </div>
  )
}
