import { useRef, useState, type ReactNode } from 'react'
import { Button, Dialog, useToast } from '@/components/ui'
import { ApiError } from '@/lib/api'
import { useGenerateDraft } from './api'
import { draftSummary, isReplaceableConflict } from './plan'
import type { GenerateRequest, PlanOut } from './types'

/**
 * Generate a rule-based draft with the 409 handling in one place: a draft already exists → confirm
 * "Replace the current draft?" (Enter confirms, retries with `replace: true`); the day is in progress →
 * toast the server's message. Render `dialog` somewhere in the tree.
 */
export function useDraftFlow(): {
  generate: (req: GenerateRequest, onSuccess?: (plan: PlanOut) => void) => void
  pending: boolean
  dialog: ReactNode
} {
  const mutation = useGenerateDraft()
  const { toast } = useToast()
  const [pendingReq, setPendingReq] = useState<GenerateRequest | null>(null)
  const onSuccessRef = useRef<((plan: PlanOut) => void) | undefined>(undefined)

  const run = (req: GenerateRequest) =>
    mutation.mutate(req, {
      onSuccess: (plan) => {
        setPendingReq(null)
        toast(draftSummary(plan.blocks.length, plan.planned_minutes), 'ok')
        onSuccessRef.current?.(plan)
      },
      onError: (err) => {
        if (err instanceof ApiError && err.status === 409) {
          if (isReplaceableConflict(err.message) && !req.replace) setPendingReq(req)
          else {
            setPendingReq(null)
            toast(err.message, 'error')
          }
        }
      },
    })

  const generate = (req: GenerateRequest, onSuccess?: (plan: PlanOut) => void) => {
    if (mutation.isPending) return
    onSuccessRef.current = onSuccess
    run(req)
  }

  const dialog = (
    <Dialog
      open={pendingReq !== null}
      onClose={() => setPendingReq(null)}
      title="Replace the current draft?"
      footer={
        <>
          <Button onClick={() => setPendingReq(null)}>Cancel</Button>
          <Button
            variant="primary"
            autoFocus
            disabled={mutation.isPending}
            onClick={() => pendingReq && run({ ...pendingReq, replace: true })}
          >
            Replace
          </Button>
        </>
      }
    >
      <p className="text-sm text-muted">
        The existing draft for this day is overwritten by a new rule-based one. Manual edits to the
        draft are lost.
      </p>
    </Dialog>
  )

  return { generate, pending: mutation.isPending, dialog }
}
