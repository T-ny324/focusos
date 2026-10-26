import { Fragment, useState } from 'react'
import { Card } from '@/components/ui'
import { useRuns } from './api'
import { relativeTime, truncate } from './proposals'

export function RunLog() {
  const runs = useRuns()
  const [open, setOpen] = useState<number | null>(null)
  const rows = runs.data ?? []
  return (
    <Card title="Run log">
      {runs.isLoading ? <p className="text-sm text-muted">Loading…</p> : null}
      {!runs.isLoading && rows.length === 0 ? (
        <p className="text-sm text-muted">No runs yet.</p>
      ) : null}
      {rows.length > 0 ? (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-muted">
              <tr>
                {['Time', 'Agent', 'Provider', 'Model', 'Prompt', 'ms', 'Error'].map((h) => (
                  <th key={h} className="px-2 py-1 font-medium">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <Fragment key={r.id}>
                  <tr
                    onClick={() => setOpen(open === r.id ? null : r.id)}
                    className="cursor-pointer border-t border-border hover:bg-panel-2"
                  >
                    <td className="whitespace-nowrap px-2 py-1" title={r.created_at}>
                      {relativeTime(r.created_at)}
                    </td>
                    <td className="px-2 py-1">{r.agent}</td>
                    <td className="px-2 py-1">{r.provider}</td>
                    <td className="px-2 py-1">{r.model ?? '—'}</td>
                    <td className="px-2 py-1">{r.prompt_version ?? '—'}</td>
                    <td className="px-2 py-1 tabular-nums">{r.duration_ms}</td>
                    <td className="px-2 py-1 text-bad" title={r.error ?? undefined}>
                      {r.error ? truncate(r.error, 40) : ''}
                    </td>
                  </tr>
                  {open === r.id ? (
                    <tr className="border-t border-border bg-panel-2">
                      <td colSpan={7} className="space-y-2 px-2 py-2">
                        <div>
                          <div className="mb-1 text-muted">inputs_summary</div>
                          <pre className="overflow-x-auto whitespace-pre-wrap font-mono">
                            {r.inputs_summary}
                          </pre>
                        </div>
                        <div>
                          <div className="mb-1 text-muted">output_raw</div>
                          <pre className="overflow-x-auto whitespace-pre-wrap font-mono">
                            {r.output_raw ?? '(none)'}
                          </pre>
                        </div>
                        {r.error ? <p className="text-bad">{r.error}</p> : null}
                      </td>
                    </tr>
                  ) : null}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </Card>
  )
}
