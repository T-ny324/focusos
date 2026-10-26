import { useProposals } from './api'
import { ProposalCard } from './ProposalCard'

/** Proposed suggestions, newest first. Renders nothing when there are none. */
export function PendingProposals({
  compact = false,
  limit,
}: {
  compact?: boolean
  limit?: number
}) {
  const q = useProposals('proposed', { refetchInterval: 10_000 })
  const items = [...(q.data ?? [])].sort((a, b) => b.created_at.localeCompare(a.created_at))
  const shown = limit === undefined ? items : items.slice(0, limit)
  if (shown.length === 0) return null
  return (
    <div className={compact ? 'space-y-1.5' : 'space-y-2'}>
      {shown.map((p) => (
        <ProposalCard key={p.id} proposal={p} compact={compact} />
      ))}
    </div>
  )
}
