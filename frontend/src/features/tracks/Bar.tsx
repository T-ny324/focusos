const FILL = {
  accent: 'bg-accent',
  ok: 'bg-ok',
  warn: 'bg-warn',
  muted: 'bg-muted',
} as const

/** Thin progress bar. Width caps at 100%; the number beside it stays honest. */
export function Bar({
  pct,
  tone = 'accent',
  className = '',
}: {
  pct: number
  tone?: keyof typeof FILL
  className?: string
}) {
  const width = Number.isFinite(pct) ? Math.min(100, Math.max(0, pct)) : 0
  return (
    <div
      role="progressbar"
      aria-valuenow={Math.round(width)}
      aria-valuemin={0}
      aria-valuemax={100}
      className={`h-1 w-full overflow-hidden rounded-full bg-panel-2 ${className}`}
    >
      <div className={`h-full ${FILL[tone]}`} style={{ width: `${width}%` }} />
    </div>
  )
}
