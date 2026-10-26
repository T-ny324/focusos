import { useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { useToast } from '@/components/ui'
import { focusKeys, useCurrentSession } from '@/features/focus'
import { useNextBlock, usePlan, useStartBlock } from './api'
import type { BlockOut } from './types'

/** Shared by the big button and the global `s` hotkey: the next block, why it can't start, and start. */
export function useStartNext() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const { toast } = useToast()
  const next = useNextBlock()
  const plan = usePlan()
  const session = useCurrentSession()
  const start = useStartBlock()

  const block: BlockOut | null = next.data?.block ?? null
  let disabledReason: string | null = null
  if (next.isLoading || plan.isLoading) disabledReason = 'Loading the plan…'
  else if (!plan.data) disabledReason = 'No plan for today'
  else if (!block) disabledReason = 'Nothing left planned today'
  else if (session.data) disabledReason = 'A session is already running — finish it first'

  const run = () => {
    if (!block || start.isPending) return
    start.mutate(block.id, {
      onSuccess: async (b) => {
        toast(`Started: ${b.action}`, 'ok')
        // the Focus page reads the current session from cache: refresh it before we land there
        await qc.refetchQueries({ queryKey: focusKeys.current })
        navigate('/focus')
      },
    })
  }

  const trigger = () => {
    if (disabledReason) toast(disabledReason)
    else run()
  }

  return {
    block,
    startsInMinutes: next.data?.starts_in_minutes ?? null,
    isOverdue: next.data?.is_overdue ?? false,
    disabledReason,
    pending: start.isPending,
    start: run,
    trigger,
  }
}
