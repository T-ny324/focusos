import type { ReactElement } from 'react'
import {
  Legend,
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
} from 'recharts'
import { confidenceLabel, formatScore, toRadarData, type RadarDatum, type StatRow } from './stats'
import { useThemeColors } from './theme'

function isDatum(value: unknown): value is RadarDatum {
  return typeof value === 'object' && value !== null && 'nowMissing' in value && 'label' in value
}

interface DotProps {
  cx: number
  cy: number
  payload: unknown
}

function isDotProps(value: unknown): value is DotProps {
  if (typeof value !== 'object' || value === null) return false
  const v = value as Record<string, unknown>
  return typeof v.cx === 'number' && typeof v.cy === 'number'
}

const DOT_RADIUS = 4

function makeDot(color: string, panel: string, missing: (d: RadarDatum) => boolean) {
  return function Dot(props: unknown): ReactElement {
    if (!isDotProps(props)) return <g />
    const hollow = isDatum(props.payload) && missing(props.payload)
    return (
      <circle
        key={`${props.cx}-${props.cy}`}
        cx={props.cx}
        cy={props.cy}
        r={DOT_RADIUS}
        fill={hollow ? panel : color}
        stroke={color}
        strokeWidth={2}
      />
    )
  }
}

interface TooltipProps {
  active?: boolean
  payload?: ReadonlyArray<{ payload?: unknown }>
}

export function StatsRadar({
  rows,
  comparedLabel,
}: {
  rows: readonly StatRow[]
  /** Label of the compared snapshot; null = nothing compared. */
  comparedLabel: string | null
}) {
  const c = useThemeColors()
  const hasCompared = comparedLabel !== null
  const data = toRadarData(rows, hasCompared)

  const renderTooltip = ({ active, payload }: TooltipProps) => {
    const datum = payload?.[0]?.payload
    if (!active || !isDatum(datum)) return null
    return (
      <div
        className="max-w-xs rounded-md border border-border bg-panel p-2 text-xs text-fg shadow-lg"
        style={{ borderColor: c.border }}
      >
        <div className="font-medium">{datum.label.replace(' (no data)', '')}</div>
        <div className="mt-1 text-muted">
          Now: <span className="text-fg">{formatScore(datum.nowMissing ? null : datum.now)}</span>
          {datum.nowMissing ? null : ` · confidence ${confidenceLabel(datum.confidence)}`}
        </div>
        {hasCompared ? (
          <div className="text-muted">
            {comparedLabel}:{' '}
            <span className="text-fg">
              {formatScore(datum.comparedMissing ? null : datum.compared)}
            </span>
          </div>
        ) : null}
        <div className="mt-1 text-muted">{datum.basis}</div>
      </div>
    )
  }

  return (
    <div role="img" aria-label="Stats radar chart">
      <ResponsiveContainer width="100%" height={320}>
        <RadarChart
          data={data}
          outerRadius="70%"
          margin={{ top: 8, right: 48, bottom: 8, left: 48 }}
        >
          <PolarGrid stroke={c.border} />
          <PolarAngleAxis dataKey="label" tick={{ fill: c.muted, fontSize: 12 }} />
          <PolarRadiusAxis
            angle={90}
            domain={[0, 100]}
            ticks={[25, 50, 75, 100]}
            tick={{ fill: c.muted, fontSize: 10 }}
            axisLine={false}
            stroke={c.border}
          />
          {hasCompared ? (
            <Radar
              name={comparedLabel}
              dataKey="compared"
              stroke={c.compared}
              strokeWidth={2}
              strokeDasharray="5 4"
              fill={c.compared}
              fillOpacity={0.12}
              dot={makeDot(c.compared, c.panel, (d) => d.comparedMissing)}
              isAnimationActive={false}
            />
          ) : null}
          <Radar
            name="Now"
            dataKey="now"
            stroke={c.current}
            strokeWidth={2}
            fill={c.current}
            fillOpacity={0.25}
            dot={makeDot(c.current, c.panel, (d) => d.nowMissing)}
            isAnimationActive={false}
          />
          <Tooltip content={renderTooltip} />
          {hasCompared ? (
            <Legend
              iconType="plainline"
              formatter={(value: string) => <span style={{ color: c.fg }}>{value}</span>}
            />
          ) : null}
        </RadarChart>
      </ResponsiveContainer>
    </div>
  )
}
