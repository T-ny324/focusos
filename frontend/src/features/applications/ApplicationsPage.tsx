import { useMemo, useState } from 'react'
import { Button, Card, Dialog, Kbd, Segmented, useToast } from '@/components/ui'
import { useHotkey } from '@/lib/hotkeys'
import { todayKey } from '@/lib/time'
import { ApplicationDialog } from './ApplicationDialog'
import {
  useApplications,
  useDeleteApplication,
  usePipelineSummary,
  useUpdateApplication,
} from './api'
import { PRIORITY_MARKS, ROLE_TYPE_LABELS, STAGES, STAGE_CLASS, STAGE_LABELS } from './labels'
import { deadlineLabel, nextStage, sortApplications, updatedLabel } from './pipeline'
import type { ApplicationOut, ApplicationStage } from './types'

type Filter = 'active' | 'all' | ApplicationStage

const FILTER_OPTIONS: { value: Filter; label: string }[] = [
  { value: 'active', label: 'Active' },
  ...STAGES.map((s) => ({ value: s.value as Filter, label: s.label })),
  { value: 'all', label: 'All' },
]

function deadlineClass(d: ReturnType<typeof deadlineLabel>): string {
  if (d.overdue) return 'text-bad'
  if (d.soon) return 'text-warn'
  return 'text-muted'
}

export function ApplicationsPage() {
  const [filter, setFilter] = useState<Filter>('active')
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [dialog, setDialog] = useState<'new' | 'edit' | null>(null)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const { toast } = useToast()

  const stage = filter === 'active' || filter === 'all' ? undefined : filter
  const activeOnly = filter === 'active'
  const { data, isLoading, isError } = useApplications(stage, activeOnly)
  const summary = usePipelineSummary()
  const update = useUpdateApplication()
  const del = useDeleteApplication()

  const rows = useMemo(() => sortApplications(data ?? []), [data])
  const selected: ApplicationOut | undefined = rows.find((r) => r.id === selectedId)
  const today = todayKey()
  const idle = dialog === null && !confirmDelete

  function move(delta: 1 | -1) {
    if (rows.length === 0) return
    const i = rows.findIndex((r) => r.id === selectedId)
    const next = i === -1 ? (delta === 1 ? 0 : rows.length - 1) : i + delta
    setSelectedId(rows[Math.min(rows.length - 1, Math.max(0, next))].id)
  }

  function openEdit() {
    if (selected) setDialog('edit')
  }

  function shift(direction: 'next' | 'prev') {
    if (!selected) return
    const to = nextStage(selected.stage, direction)
    if (to === selected.stage) {
      toast(`${STAGE_LABELS[selected.stage]} is the end of that direction.`, 'info')
      return
    }
    update.mutate({ id: selected.id, body: { stage: to } })
  }

  const opts = { group: 'Applications', enabled: idle }
  useHotkey('n', () => setDialog('new'), 'New application', opts)
  useHotkey('down', () => move(1), 'Select next application', opts)
  useHotkey('up', () => move(-1), 'Select previous application', opts)
  useHotkey('e', openEdit, 'Edit selected application', opts)
  // Enter on a focused button/link/input must do that element's thing, not open the editor.
  useHotkey(
    'enter',
    () => {
      const el = document.activeElement as HTMLElement | null
      const tag = el?.tagName.toUpperCase()
      if (tag === 'BUTTON' || tag === 'A' || tag === 'INPUT' || tag === 'TEXTAREA') return
      openEdit()
    },
    'Edit selected application',
    opts,
  )
  useHotkey(']', () => shift('next'), 'Move to next stage', opts)
  useHotkey('[', () => shift('prev'), 'Move to previous stage', opts)
  useHotkey('x', () => selected && setConfirmDelete(true), 'Delete selected application', opts)
  useHotkey('y', confirmDeleteNow, 'Confirm delete', {
    group: 'Applications',
    enabled: confirmDelete,
    scope: 'modal',
  })

  function confirmDeleteNow() {
    if (!selected) return setConfirmDelete(false)
    del.mutate(selected.id, {
      onSuccess: () => {
        setConfirmDelete(false)
        setSelectedId(null)
      },
    })
  }

  const s = summary.data
  const active = s
    ? Object.entries(s.by_stage).reduce(
        (n, [k, v]) => (k === 'rejected' || k === 'withdrawn' ? n : n + v),
        0,
      )
    : null

  // Touch alternative to the keyboard shortcuts; shown on any device with a touch screen.
  const actionBar = selected ? (
    <div
      className="mt-2 hidden flex-wrap items-center gap-2 any-pointer-coarse:flex"
      onClick={(e) => e.stopPropagation()}
    >
      <Button onClick={openEdit}>Edit</Button>
      <Button onClick={() => shift('prev')} disabled={update.isPending} aria-label="Previous stage">
        ← Stage
      </Button>
      <Button onClick={() => shift('next')} disabled={update.isPending} aria-label="Next stage">
        Stage →
      </Button>
      <Button variant="danger" className="ml-auto" onClick={() => setConfirmDelete(true)}>
        Delete
      </Button>
    </div>
  ) : null

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold">Applications</h1>
          <p className="text-sm text-muted">
            {s
              ? `Sent today ${s.applied_today} · this week ${s.applied_this_week} · active ${active}`
              : 'Loading summary…'}
          </p>
        </div>
        <Button variant="primary" hotkey="n" onClick={() => setDialog('new')}>
          New
        </Button>
      </header>

      {s && s.due_soon.length > 0 ? (
        <Card title="Due soon">
          <ul className="flex flex-wrap gap-x-5 gap-y-1 text-sm">
            {s.due_soon.map((a) => {
              const d = deadlineLabel(a.deadline, today, a.stage)
              return (
                <li key={a.id}>
                  {a.company} · {a.role} ·{' '}
                  <span className={d.overdue ? 'text-bad' : 'text-warn'}>{d.text}</span>
                </li>
              )
            })}
          </ul>
        </Card>
      ) : null}

      <div className="overflow-x-auto">
        <Segmented
          options={FILTER_OPTIONS}
          value={filter}
          onChange={(v) => {
            setFilter(v)
            setSelectedId(null)
          }}
        />
      </div>

      <Card>
        {isLoading ? (
          <p className="text-sm text-muted">Loading…</p>
        ) : isError ? (
          <p className="text-sm text-bad">Could not load applications.</p>
        ) : rows.length === 0 ? (
          <p className="text-sm text-muted">
            {filter === 'active' || filter === 'all'
              ? 'No applications yet. '
              : `Nothing in ${STAGE_LABELS[filter]}. `}
            <span className="pointer-coarse:hidden">
              <Kbd>n</Kbd> adds one.
            </span>
            <span className="hidden pointer-coarse:inline">Tap New to add one.</span>
          </p>
        ) : (
          <>
            <ul className="-mx-1 sm:hidden">
              {rows.map((a) => {
                const d = deadlineLabel(a.deadline, today, a.stage)
                const isSel = a.id === selectedId
                return (
                  <li
                    key={a.id}
                    aria-selected={isSel}
                    onClick={() => setSelectedId(a.id)}
                    className={`cursor-pointer border-t border-border px-2 py-2 first:border-t-0 ${
                      isSel ? 'bg-panel-2 outline outline-1 -outline-offset-1 outline-accent' : ''
                    }`}
                  >
                    <div className="flex items-baseline gap-2 text-sm">
                      <span className="font-mono text-xs text-muted">
                        {PRIORITY_MARKS[a.priority] ?? a.priority}
                      </span>
                      <span className="min-w-0 truncate font-medium">{a.company}</span>
                      <span
                        className={`ml-auto shrink-0 rounded border px-1.5 py-0.5 text-xs ${STAGE_CLASS[a.stage]}`}
                      >
                        {STAGE_LABELS[a.stage]}
                      </span>
                    </div>
                    <p className="text-sm">{a.role}</p>
                    <p className="text-xs text-muted">
                      {ROLE_TYPE_LABELS[a.role_type]} ·{' '}
                      <span className={deadlineClass(d)}>{d.text}</span> ·{' '}
                      {updatedLabel(a.updated_at)}
                    </p>
                    {a.next_action ? <p className="mt-0.5 text-sm">{a.next_action}</p> : null}
                    {a.url ? (
                      <a
                        href={a.url}
                        target="_blank"
                        rel="noreferrer"
                        className="text-xs text-accent"
                        onClick={(e) => e.stopPropagation()}
                      >
                        open posting ↗
                      </a>
                    ) : null}
                    {isSel ? actionBar : null}
                  </li>
                )
              })}
            </ul>
            <div className="overflow-x-auto max-sm:hidden">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-[11px] uppercase tracking-wider text-muted">
                    <th className="pr-2 pb-1.5 font-medium">Pri</th>
                    <th className="pr-2 pb-1.5 font-medium">Company</th>
                    <th className="pr-2 pb-1.5 font-medium">Role</th>
                    <th className="pr-2 pb-1.5 font-medium">Type</th>
                    <th className="pr-2 pb-1.5 font-medium">Stage</th>
                    <th className="pr-2 pb-1.5 font-medium">Next action</th>
                    <th className="pr-2 pb-1.5 font-medium">Deadline</th>
                    <th className="pb-1.5 font-medium">Updated</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((a) => {
                    const d = deadlineLabel(a.deadline, today, a.stage)
                    const isSel = a.id === selectedId
                    return (
                      <tr
                        key={a.id}
                        ref={(el) => {
                          if (isSel) el?.scrollIntoView({ block: 'nearest' })
                        }}
                        onClick={() => setSelectedId(a.id)}
                        onDoubleClick={() => {
                          setSelectedId(a.id)
                          setDialog('edit')
                        }}
                        aria-selected={isSel}
                        className={`cursor-pointer border-t border-border align-top hover:bg-panel-2 ${
                          isSel
                            ? 'bg-panel-2 outline outline-1 -outline-offset-1 outline-accent'
                            : ''
                        }`}
                      >
                        <td className="py-1.5 pr-2 font-mono text-xs text-muted">
                          {PRIORITY_MARKS[a.priority] ?? a.priority}
                        </td>
                        <td className="py-1.5 pr-2 font-medium">
                          {a.url ? (
                            <a
                              href={a.url}
                              target="_blank"
                              rel="noreferrer"
                              className="hover:text-accent"
                              onClick={(e) => e.stopPropagation()}
                            >
                              {a.company}
                            </a>
                          ) : (
                            a.company
                          )}
                        </td>
                        <td className="py-1.5 pr-2">{a.role}</td>
                        <td className="py-1.5 pr-2 text-xs text-muted">
                          {ROLE_TYPE_LABELS[a.role_type]}
                        </td>
                        <td className="py-1.5 pr-2">
                          <span
                            className={`rounded border px-1.5 py-0.5 text-xs ${STAGE_CLASS[a.stage]}`}
                          >
                            {STAGE_LABELS[a.stage]}
                          </span>
                        </td>
                        <td
                          className="max-w-[18rem] truncate py-1.5 pr-2"
                          title={a.next_action ?? ''}
                        >
                          {a.next_action ?? <span className="text-muted">—</span>}
                        </td>
                        <td className={`py-1.5 pr-2 whitespace-nowrap ${deadlineClass(d)}`}>
                          {d.text}
                        </td>
                        <td className="py-1.5 text-xs whitespace-nowrap text-muted">
                          {updatedLabel(a.updated_at)}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </>
        )}
      </Card>

      {selected ? <div className="max-sm:hidden">{actionBar}</div> : null}

      <p className="text-xs text-muted pointer-coarse:hidden">
        <Kbd>↑</Kbd> <Kbd>↓</Kbd> select · <Kbd>e</Kbd> edit · <Kbd>[</Kbd> <Kbd>]</Kbd> stage ·{' '}
        <Kbd>x</Kbd> delete · <Kbd>n</Kbd> new
      </p>

      <ApplicationDialog
        open={dialog !== null}
        onClose={() => setDialog(null)}
        editing={dialog === 'edit' ? selected : undefined}
      />

      <Dialog
        open={confirmDelete}
        onClose={() => setConfirmDelete(false)}
        title="Delete application?"
        footer={
          <>
            <Button onClick={() => setConfirmDelete(false)}>Cancel</Button>
            <Button variant="danger" hotkey="y" disabled={del.isPending} onClick={confirmDeleteNow}>
              Delete
            </Button>
          </>
        }
      >
        <p className="text-sm">
          {selected ? `${selected.company} · ${selected.role}` : ''} will be removed permanently.
        </p>
      </Dialog>
    </div>
  )
}
