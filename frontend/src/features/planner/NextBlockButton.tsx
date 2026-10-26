import { Button, Kbd } from '@/components/ui'
import { hhmm } from './plan'
import { useStartNext } from './useStartNext'

function startsIn(minutes: number | null, overdue: boolean): string | null {
  if (minutes === null) return null
  if (overdue) return `${Math.abs(minutes)} min late`
  return minutes === 0 ? 'now' : `in ${minutes} min`
}

/**
 * The one big primary button. Does not register `s` itself (StartNextBlockHotkey does, once, in
 * GlobalActions), so it can appear on several pages.
 */
export function NextBlockButton({ className = '' }: { className?: string }) {
  const { block, startsInMinutes, isOverdue, disabledReason, pending, start } = useStartNext()
  const when = startsIn(startsInMinutes, isOverdue)
  return (
    <div className={className}>
      <Button
        variant="primary"
        disabled={disabledReason !== null || pending}
        onClick={start}
        title={disabledReason ?? undefined}
        className="w-full justify-between px-4 py-3 text-base"
      >
        <span className="flex min-w-0 flex-col items-start text-left">
          <span>{pending ? 'Starting…' : 'Start next block'}</span>
          {block ? (
            <span className="max-w-full truncate text-xs font-normal opacity-80">
              {hhmm(block.start_time)}–{hhmm(block.end_time)}
              {when ? ` (${when})` : ''} · {block.action}
            </span>
          ) : null}
        </span>
        <Kbd>s</Kbd>
      </Button>
      {disabledReason ? <p className="mt-1.5 text-xs text-muted">{disabledReason}</p> : null}
    </div>
  )
}
