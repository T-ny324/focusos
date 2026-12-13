import { useRef, useState, type KeyboardEvent } from 'react'
import { Button, Dialog, Field, Input, useToast } from '@/components/ui'
import { useDeleteProjectLogEntry, useLogProjectEntry, useProjectLog } from './api'
import { formatMinutesCompact } from './progress'
import { parseMinutesInput } from './projects'
import type { ProjectOut } from './types'

/**
 * "Log work" on a project → POST /tracks/projects/{id}/log. Two single-line fields (what I did,
 * minutes); Enter submits from either, the dialog stays open for another entry and shows the
 * latest entries. Esc closes.
 */
export function LogWorkDialog({
  project,
  onClose,
}: {
  project: ProjectOut | null
  onClose: () => void
}) {
  return (
    <Dialog
      open={project !== null}
      onClose={onClose}
      title={project ? `Log work · ${project.name}` : ''}
    >
      {project ? <LogForm key={project.id} project={project} onClose={onClose} /> : null}
    </Dialog>
  )
}

function LogForm({ project, onClose }: { project: ProjectOut; onClose: () => void }) {
  const [text, setText] = useState('')
  const [minutesText, setMinutesText] = useState('')
  const textRef = useRef<HTMLInputElement>(null)
  const { toast } = useToast()
  const log = useLogProjectEntry()
  const recent = useProjectLog(project.id, 5)
  const removeEntry = useDeleteProjectLogEntry()

  const minutes = parseMinutesInput(minutesText)

  function submit() {
    if (log.isPending || text.trim() === '' || minutes === null) return
    log.mutate(
      { id: project.id, body: { text: text.trim(), minutes } },
      {
        onSuccess: () => {
          toast(
            `Logged${minutes > 0 ? ` ${formatMinutesCompact(minutes)}` : ''} on ${project.name}`,
            'ok',
          )
          setText('')
          setMinutesText('')
          textRef.current?.focus()
        },
      },
    )
  }

  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') {
      e.preventDefault()
      submit()
    }
  }

  return (
    <div className="space-y-3">
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault()
          submit()
        }}
      >
        <div className="grid grid-cols-[1fr_6rem] gap-3">
          <Field label="What I did">
            <Input
              ref={textRef}
              autoFocus
              value={text}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={onKey}
              placeholder="e.g. got the TX state machine passing in sim"
            />
          </Field>
          <Field label="Minutes" error={minutes === null ? '45, 1h30… (max 24h)' : null}>
            <Input
              inputMode="text"
              value={minutesText}
              onChange={(e) => setMinutesText(e.target.value)}
              onKeyDown={onKey}
              placeholder="0"
              aria-label="Minutes (max 1440)"
            />
          </Field>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-[11px] text-muted">
            <span className="pointer-coarse:hidden">
              Enter logs and keeps this open · Esc closes ·{' '}
            </span>
            total {formatMinutesCompact(project.total_minutes)}
          </span>
          <div className="flex gap-2">
            <Button type="button" onClick={onClose}>
              Close
            </Button>
            <Button
              type="submit"
              variant="primary"
              disabled={log.isPending || text.trim() === '' || minutes === null}
              hotkey="enter"
            >
              Log
            </Button>
          </div>
        </div>
      </form>
      <div className="border-t border-border pt-2">
        <h3 className="mb-1 text-[11px] uppercase tracking-wider text-muted">Recent entries</h3>
        {recent.data && recent.data.length > 0 ? (
          <ul className="space-y-0.5">
            {recent.data.map((e) => (
              <li key={e.id} className="flex gap-2 text-xs">
                <span className="w-20 shrink-0 font-mono text-muted">{e.day_key.slice(5)}</span>
                <span className="min-w-0 flex-1 truncate" title={e.text}>
                  {e.text}
                </span>
                <span className="shrink-0 font-mono text-muted">
                  {e.minutes > 0 ? formatMinutesCompact(e.minutes) : '—'}
                </span>
                <button
                  type="button"
                  aria-label="Delete entry"
                  title="Delete entry"
                  disabled={removeEntry.isPending}
                  className="shrink-0 px-1 text-muted hover:text-bad pointer-coarse:px-3 pointer-coarse:py-2"
                  onClick={() => {
                    if (!window.confirm(`Delete this entry (“${e.text}”)?`)) return
                    removeEntry.mutate(
                      { id: project.id, entryId: e.id },
                      { onSuccess: () => toast('Entry deleted', 'ok') },
                    )
                  }}
                >
                  ×
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-xs text-muted">{recent.isPending ? 'Loading…' : 'No entries yet.'}</p>
        )}
      </div>
    </div>
  )
}
