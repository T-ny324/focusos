import type { KeyboardEvent } from 'react'
import { confidenceLabel, deltaOf, formatDelta, formatScore, type StatRow } from './stats'

export function StatsTable({
  rows,
  comparedHeader,
  comparedLoading = false,
  selectedKey,
  onSelect,
}: {
  rows: readonly StatRow[]
  /** Header for the compared column; null hides it. */
  comparedHeader: string | null
  /** Compared snapshot detail still loading: show “…” instead of a misleading “no data”. */
  comparedLoading?: boolean
  selectedKey: string | null
  onSelect: (key: string) => void
}) {
  const onKey = (e: KeyboardEvent<HTMLTableRowElement>, key: string) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      onSelect(key)
    }
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-border text-left text-xs text-muted">
            <th className="py-1.5 pr-3 font-medium">Attribute</th>
            <th className="py-1.5 pr-3 text-right font-medium">Now</th>
            {comparedHeader !== null ? (
              <>
                <th
                  className="max-w-40 truncate py-1.5 pr-3 text-right font-medium"
                  title={comparedHeader}
                >
                  {comparedHeader}
                </th>
                <th className="py-1.5 pr-3 text-right font-medium">Δ</th>
              </>
            ) : null}
            <th className="py-1.5 pr-3 font-medium">Confidence</th>
            <th className="py-1.5 font-medium">Basis</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const delta = deltaOf(r.now, r.compared)
            const selected = r.attribute_key === selectedKey
            return (
              <tr
                key={r.attribute_key}
                tabIndex={0}
                aria-selected={selected}
                onClick={() => onSelect(r.attribute_key)}
                onKeyDown={(e) => onKey(e, r.attribute_key)}
                className={`cursor-pointer pointer-coarse:h-11 border-b border-border/60 outline-none hover:bg-panel-2 focus-visible:bg-panel-2 focus-visible:ring-1 focus-visible:ring-accent ${
                  selected ? 'bg-panel-2' : ''
                }`}
              >
                <td className="py-1.5 pr-3 font-medium">{r.name}</td>
                <td
                  className={`py-1.5 pr-3 text-right tabular-nums ${r.now === null ? 'text-muted' : ''}`}
                >
                  {formatScore(r.now)}
                </td>
                {comparedHeader !== null ? (
                  <>
                    <td
                      className={`py-1.5 pr-3 text-right tabular-nums ${r.compared === null ? 'text-muted' : ''}`}
                    >
                      {comparedLoading ? '…' : formatScore(r.compared)}
                    </td>
                    <td
                      className={`py-1.5 pr-3 text-right tabular-nums ${
                        delta === null || delta.sign === ''
                          ? 'text-muted'
                          : delta.sign === '+'
                            ? 'text-ok'
                            : 'text-bad'
                      }`}
                    >
                      {comparedLoading ? '…' : formatDelta(delta)}
                    </td>
                  </>
                ) : null}
                <td className="py-1.5 pr-3">
                  <span title={`${Math.round(r.confidence * 100)}%`}>
                    {confidenceLabel(r.confidence)}
                  </span>
                </td>
                <td
                  className="min-w-48 py-1.5 text-xs text-muted sm:max-w-64 sm:truncate"
                  title={r.basis}
                >
                  {r.basis}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
