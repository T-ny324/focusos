import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { useTrend } from './api'
import { KIND_COLORS, KIND_LABELS, KINDS, TREND_WEEKS } from './labels'
import { kindsWithData, lastWeekKeys, pivotTrend, type TrendRow } from './stats'

// Mirror of the tokens in src/index.css (SVG attributes can't reliably read CSS variables).
const MUTED = '#8b93a1'
const BORDER = '#262b33'
const AXIS_TICK = { fill: MUTED, fontSize: 11 }

/** Accuracy per ISO week, one line per kind, last 12 weeks (weeks without attempts are gaps). */
export function TrendChart({ dayKey }: { dayKey: string }) {
  const trend = useTrend(TREND_WEEKS)
  const rows = pivotTrend(trend.data ?? [], lastWeekKeys(TREND_WEEKS, dayKey))
  const kinds = kindsWithData(rows)

  if (trend.isError) return <p className="text-sm text-bad">Can't load the trend.</p>
  if (trend.isSuccess && kinds.length === 0) {
    return <p className="text-sm text-muted">No questions in the last {TREND_WEEKS} weeks.</p>
  }
  return (
    <div>
      <div className="mb-2 flex flex-wrap gap-4 text-xs text-muted" aria-label="Legend">
        {kinds.map((k) => (
          <span key={k} className="inline-flex items-center gap-1.5">
            <span
              className="inline-block h-2 w-2 rounded-full"
              style={{ background: KIND_COLORS[k] }}
            />
            {KIND_LABELS[k]}
          </span>
        ))}
      </div>
      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={rows} margin={{ top: 4, right: 8, left: -16, bottom: 0 }}>
          <CartesianGrid stroke={BORDER} vertical={false} />
          <XAxis
            dataKey="label"
            tick={AXIS_TICK}
            axisLine={{ stroke: BORDER }}
            tickLine={false}
            interval={0}
          />
          <YAxis
            domain={[0, 100]}
            ticks={[0, 50, 100]}
            tickFormatter={(v: number) => `${v}%`}
            tick={AXIS_TICK}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            cursor={{ stroke: BORDER }}
            content={(p) => <TrendTooltip active={p.active} payload={p.payload} />}
          />
          {kinds.map((k) => (
            <Line
              key={k}
              type="monotone"
              dataKey={k}
              name={KIND_LABELS[k]}
              stroke={KIND_COLORS[k]}
              strokeWidth={2}
              dot={{ r: 3, strokeWidth: 0, fill: KIND_COLORS[k] }}
              activeDot={{ r: 4, strokeWidth: 0 }}
              connectNulls
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

function TrendTooltip({
  active,
  payload,
}: {
  active?: boolean
  payload?: ReadonlyArray<{ payload?: unknown }>
}) {
  const row = payload?.[0]?.payload as TrendRow | undefined
  if (!active || !row) return null
  const kinds = KINDS.filter((k) => row.attempts[k] > 0)
  return (
    <div className="rounded-md border border-border bg-panel px-2.5 py-2 text-xs shadow-lg">
      <div className="mb-1 font-medium text-fg">{row.week_key}</div>
      {kinds.length === 0 ? (
        <div className="text-muted">no attempts</div>
      ) : (
        kinds.map((k) => (
          <div key={k} className="flex items-center gap-2">
            <span
              className="inline-block h-2 w-2 rounded-full"
              style={{ background: KIND_COLORS[k] }}
            />
            <span className="text-muted">{KIND_LABELS[k]}</span>
            <span className="ml-auto pl-3 font-mono text-fg">
              {row[k] ?? 0}% · {row.attempts[k]} {row.attempts[k] === 1 ? 'attempt' : 'attempts'}
            </span>
          </div>
        ))
      )}
    </div>
  )
}
