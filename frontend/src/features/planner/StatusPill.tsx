import type { BlockStatus, SkipReason } from './types'

const STYLES: Record<BlockStatus, string> = {
  planned: 'border-border text-muted',
  active: 'border-accent/60 text-accent',
  done: 'border-ok/50 text-ok',
  partial: 'border-warn/50 text-warn',
  skipped: 'border-bad/50 text-bad',
  moved: 'border-border text-muted opacity-70',
}

export function StatusPill({
  status,
  skipReason,
  className = '',
}: {
  status: BlockStatus
  skipReason?: SkipReason | null
  className?: string
}) {
  return (
    <span
      className={`inline-block whitespace-nowrap rounded-full border px-2 py-0.5 text-xs ${STYLES[status]} ${className}`}
    >
      {status}
      {status === 'skipped' && skipReason ? ` · ${skipReason}` : ''}
    </span>
  )
}
