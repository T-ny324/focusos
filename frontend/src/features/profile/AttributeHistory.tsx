import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { useHistory } from './api'
import {
  confidenceLabel,
  formatScore,
  toHistoryPoints,
  type HistoryChartPoint as Point,
} from './stats'
import { useThemeColors } from './theme'

function isPoint(value: unknown): value is Point {
  return typeof value === 'object' && value !== null && 'idx' in value && 'title' in value
}

interface TooltipProps {
  active?: boolean
  payload?: ReadonlyArray<{ payload?: unknown }>
}

export function AttributeHistory({
  attributeKey,
  nowDay,
}: {
  attributeKey: string
  nowDay: string | null
}) {
  const history = useHistory(attributeKey)
  const c = useThemeColors()

  if (history.isError) return <p className="text-sm text-bad">Could not load the history.</p>
  if (!history.data) return <p className="text-sm text-muted">Loading history…</p>
  const h = history.data
  const data = toHistoryPoints(h, nowDay)

  const renderTooltip = ({ active, payload }: TooltipProps) => {
    const p = payload?.[0]?.payload
    if (!active || !isPoint(p)) return null
    return (
      <div className="rounded-md border border-border bg-panel p-2 text-xs text-fg shadow-lg">
        <div className="font-medium">{p.title}</div>
        <div className="text-muted">{p.day}</div>
        {p.name !== null && p.name !== h.name ? (
          <div className="text-muted">Named “{p.name}” then</div>
        ) : null}
        <div className="mt-1 text-muted">
          Score: <span className="text-fg">{formatScore(p.score)}</span>
          {p.score === null ? null : ` · confidence ${confidenceLabel(p.confidence)}`}
        </div>
      </div>
    )
  }

  return (
    <div>
      <h3 className="mb-1 text-sm font-medium">{h.name} over time</h3>
      {h.points.length === 0 ? (
        <p className="text-sm text-muted">No snapshots yet — save one to start the history.</p>
      ) : null}
      <ResponsiveContainer width="100%" height={220}>
        <LineChart data={data} margin={{ top: 8, right: 16, bottom: 4, left: 0 }}>
          <CartesianGrid stroke={c.border} strokeDasharray="3 3" />
          <XAxis
            dataKey="idx"
            type="number"
            domain={[0, Math.max(data.length - 1, 1)]}
            ticks={data.map((d) => d.idx)}
            tickFormatter={(i: number) => data[i]?.day.slice(5) ?? ''}
            tick={{ fill: c.muted, fontSize: 11 }}
            stroke={c.border}
            interval="preserveStartEnd"
          />
          <YAxis
            domain={[0, 100]}
            ticks={[0, 25, 50, 75, 100]}
            tick={{ fill: c.muted, fontSize: 11 }}
            stroke={c.border}
            width={32}
          />
          <Tooltip content={renderTooltip} />
          <Line
            type="monotone"
            dataKey="score"
            stroke={c.current}
            strokeWidth={2}
            dot={{ r: 4, fill: c.current, stroke: c.current }}
            activeDot={{ r: 5 }}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
