import { useState } from 'react'
import { Button, useToast } from '@/components/ui'
import { useHotkey } from '@/lib/hotkeys'
import { todayKey } from '@/lib/time'
import { AddProjectDialog } from './AddProjectDialog'
import { useDeleteProject, useProjects, useUpdateProject } from './api'
import { useLatest } from './hooks'
import { LogWorkDialog } from './LogWorkDialog'
import { formatMinutesCompact, groupByTier } from './progress'
import { relativeDay, sortProjects } from './projects'
import { TrackBadge } from './TrackBadge'
import type { ProjectOut, ProjectStatus, Track } from './types'

const GROUP = 'Tracks'
const STATUS_CLASS: Record<ProjectStatus, string> = {
  active: 'text-ok',
  paused: 'text-warn',
  done: 'text-muted',
}

function ProjectStatusPill({ status }: { status: ProjectStatus }) {
  return (
    <span className={`text-[11px] uppercase tracking-wider ${STATUS_CLASS[status]}`}>{status}</span>
  )
}

/**
 * Engineering projects grouped by track (Tier 1 → 3). Selection is click-based and separate from
 * the TradingInterview panel's j/k model (that one is tied to its module list).
 */
export function ProjectsSection({ tracks }: { tracks: Track[] }) {
  const [showDone, setShowDone] = useState(false)
  const projects = useProjects(undefined, showDone)
  const update = useUpdateProject()
  const remove = useDeleteProject()
  const { toast } = useToast()
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [addOpen, setAddOpen] = useState(false)
  const [editId, setEditId] = useState<number | null>(null)
  const [logId, setLogId] = useState<number | null>(null)

  const list = sortProjects(projects.data ?? [])
  const byTrack = new Map<string, ProjectOut[]>()
  for (const p of list) byTrack.set(p.track_key, [...(byTrack.get(p.track_key) ?? []), p])
  const groups = groupByTier(tracks.filter((t) => t.active || byTrack.has(t.key)))
  const known = new Set(tracks.map((t) => t.key))
  const orphans = list.filter((p) => !known.has(p.track_key))
  const today = todayKey()

  const editing = list.find((p) => p.id === editId) ?? null
  const logging = list.find((p) => p.id === logId) ?? null
  const selected = list.find((p) => p.id === selectedId) ?? null
  const anyOpen = addOpen || editId !== null || logId !== null

  // Visual order: tier groups, then orphans (same order the rows are rendered in).
  const ordered = [
    ...groups.flatMap((g) => g.tracks.flatMap((t) => byTrack.get(t.key) ?? [])),
    ...orphans,
  ]
  const latest = useLatest({ selected, ordered })

  const opts = { group: GROUP, enabled: !anyOpen }
  const move = (delta: 1 | -1) => {
    const { ordered: o, selected: s } = latest.current
    if (o.length === 0) return
    const i = s ? o.findIndex((p) => p.id === s.id) : -1
    const next =
      i < 0 ? (delta === 1 ? 0 : o.length - 1) : Math.min(Math.max(i + delta, 0), o.length - 1)
    setSelectedId(o[next].id)
  }
  useHotkey('down', () => move(1), 'Select next project', opts)
  useHotkey('up', () => move(-1), 'Select previous project', opts)
  useHotkey('p', () => setAddOpen(true), 'New project', opts)
  useHotkey(
    'w',
    () => {
      const { selected: s, ordered: o } = latest.current
      const target = s ?? o.find((p) => p.status === 'active')
      if (target && target.status !== 'done') setLogId(target.id)
    },
    'Log work on selected (or first active) project',
    opts,
  )
  useHotkey(
    'e',
    () => {
      const s = latest.current.selected
      if (s) setEditId(s.id)
    },
    'Edit selected project',
    opts,
  )

  const del = (p: ProjectOut) => {
    if (!window.confirm(`Delete “${p.name}”? Its work log goes with it.`)) return
    remove.mutate(p.id, { onSuccess: () => toast(`Deleted “${p.name}”`, 'ok') })
  }
  const setStatus = (p: ProjectOut, status: ProjectStatus) =>
    update.mutate({ id: p.id, patch: { status } })

  const row = (p: ProjectOut) => (
    <li
      key={p.id}
      aria-selected={p.id === selectedId}
      onClick={() => setSelectedId(p.id)}
      className={`cursor-pointer border-t border-border px-3 py-1.5 first:border-t-0 ${
        p.id === selectedId ? 'bg-panel-2' : 'hover:bg-panel-2/50'
      } ${p.status === 'done' ? 'opacity-60' : ''}`}
    >
      <div className="flex flex-wrap items-baseline gap-x-2 text-sm">
        <span className="min-w-0 truncate font-medium">{p.name}</span>
        <ProjectStatusPill status={p.status} />
        <span className="ml-auto shrink-0 font-mono text-[11px] text-muted">
          {formatMinutesCompact(p.total_minutes)} · last {relativeDay(p.last_entry_at, today)}
        </span>
      </div>
      <p className="truncate text-xs text-muted" title={p.goal}>
        {p.goal}
      </p>
      {p.next_action ? (
        <p className="mt-0.5 text-sm" title={p.next_action}>
          <span className="mr-1.5 text-[10px] uppercase tracking-wider text-accent">next</span>
          {p.next_action}
        </p>
      ) : null}
      {p.blockers ? (
        <p className="truncate text-xs text-muted" title={p.blockers}>
          blocked: {p.blockers}
        </p>
      ) : null}
      <div className="mt-1 flex flex-wrap items-center gap-1.5">
        <Button
          className="px-2 py-0.5 text-xs"
          disabled={p.status === 'done'}
          title={p.status === 'done' ? 'Reopen the project to log work' : undefined}
          onClick={(e) => {
            e.stopPropagation()
            setLogId(p.id)
          }}
        >
          Log work
        </Button>
        <Button
          className="px-2 py-0.5 text-xs"
          onClick={(e) => {
            e.stopPropagation()
            setEditId(p.id)
          }}
        >
          Edit
        </Button>
        {(['active', 'paused', 'done'] as const)
          .filter((s) => s !== p.status)
          .map((s) => (
            <button
              key={s}
              type="button"
              className="px-1 text-xs text-muted hover:text-fg pointer-coarse:px-2 pointer-coarse:py-2.5"
              onClick={(e) => {
                e.stopPropagation()
                setStatus(p, s)
              }}
            >
              {s === 'done' ? 'mark done' : s === 'active' ? 'resume' : 'pause'}
            </button>
          ))}
        <button
          type="button"
          aria-label={`Delete ${p.name}`}
          title="Delete"
          className="ml-auto px-1 text-muted hover:text-bad pointer-coarse:px-3 pointer-coarse:py-2"
          onClick={(e) => {
            e.stopPropagation()
            del(p)
          }}
        >
          ×
        </button>
      </div>
    </li>
  )

  return (
    <section>
      <div className="mb-2 flex items-center gap-3">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-muted">Projects</h2>
        <Button className="px-2 py-0.5 text-xs" hotkey="p" onClick={() => setAddOpen(true)}>
          New project
        </Button>
        <label className="ml-auto flex items-center gap-1.5 text-xs text-muted pointer-coarse:py-2">
          <input
            type="checkbox"
            checked={showDone}
            onChange={(e) => setShowDone(e.target.checked)}
            className="h-3.5 w-3.5 accent-[var(--color-accent)] pointer-coarse:h-5 pointer-coarse:w-5"
          />
          show done
        </label>
      </div>
      {projects.isError ? <p className="text-sm text-bad">Can't load projects.</p> : null}
      {list.length === 0 && !projects.isPending ? (
        <p className="text-xs text-muted">
          No projects yet. Add one with a goal and a concrete next action (e.g. “write the testbench
          for the baud generator”).
        </p>
      ) : null}
      <div className="space-y-2">
        {groups.flatMap((g) =>
          g.tracks
            .filter((t) => byTrack.has(t.key))
            .map((t) => (
              <div key={t.key} className="rounded-md border border-border bg-panel">
                <div className="flex items-center gap-2 px-3 py-1.5">
                  <TrackBadge trackKey={t.key} tracks={tracks} className="text-sm" />
                  <span className="text-[10px] uppercase tracking-wider text-muted">
                    tier {t.tier}
                  </span>
                </div>
                <ul>{(byTrack.get(t.key) ?? []).map(row)}</ul>
              </div>
            )),
        )}
        {orphans.length > 0 ? (
          <div className="rounded-md border border-border bg-panel">
            <ul>{orphans.map(row)}</ul>
          </div>
        ) : null}
      </div>
      <AddProjectDialog
        open={addOpen}
        onClose={() => setAddOpen(false)}
        project={null}
        tracks={tracks}
      />
      <AddProjectDialog
        open={editing !== null}
        onClose={() => setEditId(null)}
        project={editing}
        tracks={tracks}
      />
      <LogWorkDialog project={logging} onClose={() => setLogId(null)} />
    </section>
  )
}
