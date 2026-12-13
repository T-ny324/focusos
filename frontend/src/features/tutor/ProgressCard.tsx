import { useState } from 'react'
import { Button, Card, useToast } from '@/components/ui'
import { barWidth, formatPct, splitByStatus, trackSummary } from './progress'
import { useProgress, useRestoreTrack } from './api'
import type { TrackProgressOut } from './types'

function Bar({ value, colour }: { value: number | null; colour?: string | null }) {
  return (
    <div
      className="h-2 w-full overflow-hidden rounded-full bg-panel-2"
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={value === null ? undefined : Math.round(value)}
    >
      <div
        className="h-full rounded-full bg-accent"
        style={{ width: `${barWidth(value)}%`, ...(colour ? { backgroundColor: colour } : {}) }}
      />
    </div>
  )
}

function TrackRow({ track }: { track: TrackProgressOut }) {
  const [open, setOpen] = useState(false)
  return (
    <li className="rounded-md border border-border/60">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className="block w-full space-y-1 px-3 py-2 text-left hover:bg-panel-2"
      >
        <span className="flex items-baseline justify-between gap-3 text-sm">
          <span className="font-medium">{track.name}</span>
          <span className="tabular-nums text-muted">{formatPct(track.progress)}</span>
        </span>
        <Bar value={track.progress} colour={track.colour} />
        <span className="block text-xs text-muted">{trackSummary(track)}</span>
      </button>
      {open ? (
        <ul className="space-y-0.5 border-t border-border/60 px-3 py-2 text-xs">
          {track.topic_levels.length === 0 ? (
            <li className="text-muted">No topics in this track.</li>
          ) : (
            track.topic_levels.map((l) => (
              <li
                key={l.topic_id}
                className={`flex justify-between gap-3 ${l.active ? '' : 'opacity-50'}`}
              >
                <span>
                  {l.name}
                  {l.active ? '' : ' (archived)'}
                </span>
                <span className="text-muted">
                  {l.label} · {l.attempts} {l.attempts === 1 ? 'attempt' : 'attempts'}
                </span>
              </li>
            ))
          )}
        </ul>
      ) : null}
    </li>
  )
}

export function ProgressCard() {
  const q = useProgress(true)
  const restore = useRestoreTrack()
  const { toastError, toast } = useToast()
  const [showArchived, setShowArchived] = useState(false)

  const data = q.data
  const { active, archived } = splitByStatus(data?.tracks ?? [])

  return (
    <Card title="Learning progress">
      {q.isLoading ? (
        <p className="text-sm text-muted">Loading…</p>
      ) : q.isError || !data ? (
        <p className="text-sm text-bad">Could not load progress.</p>
      ) : active.length === 0 && archived.length === 0 ? (
        <p className="text-sm text-muted">
          No learning tracks yet. Add them in Settings → Learning tracks.
        </p>
      ) : (
        <div className="space-y-3">
          <div className="space-y-1">
            <div className="flex items-baseline justify-between text-sm">
              <span className="font-medium">Overall</span>
              <span className="tabular-nums text-muted">{formatPct(data.overall)}</span>
            </div>
            <Bar value={data.overall} />
            <p className="text-xs text-muted">
              Weight-weighted mean of active tracks; archived tracks are excluded.
            </p>
          </div>
          {active.length === 0 ? (
            <p className="text-sm text-muted">No active tracks.</p>
          ) : (
            <ul className="space-y-2">
              {active.map((t) => (
                <TrackRow key={t.id} track={t} />
              ))}
            </ul>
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
                <ul className="mt-2 space-y-1">
                  {archived.map((t) => (
                    <li
                      key={t.id}
                      className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 text-sm opacity-80"
                    >
                      <span>
                        {t.name}{' '}
                        <span className="text-xs text-muted">
                          {t.progress === null ? 'no data' : `frozen at ${formatPct(t.progress)}`}
                        </span>
                      </span>
                      <Button
                        disabled={restore.isPending}
                        onClick={() =>
                          restore.mutate(t.slug, {
                            onSuccess: () => toast(`Restored ${t.name}`, 'ok'),
                            onError: (e) => toastError(e),
                          })
                        }
                      >
                        Restore
                      </Button>
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          ) : null}
        </div>
      )}
    </Card>
  )
}
