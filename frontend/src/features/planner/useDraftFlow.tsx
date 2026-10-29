import { useRef, useState, type ReactNode } from 'react'
import { Button, Dialog, useToast } from '@/components/ui'
import { ApiError } from '@/lib/api'
import { useGenerateDraft } from './api'
import { draftSummary, isReplaceableConflict, replaceDialogBody, replaceDialogTitle } from './plan'
import type { GenerateRequest, GenerateResult, PlanOut } from './types'

/**
 * Generate a rule-based draft with the 409 handling in one place: a draft already exists → confirm
 * "Replace the current draft?" (Enter confirms, retries with `replace: true`); the day is in progress →
 * toast the server's message. Render `dialog` somewhere in the tree.
 */
export function useDraftFlow(): {
  generate: (
    req: GenerateRequest,
    onSuccess?: (plan: PlanOut, result: GenerateResult) => void,
  ) => void
  pending: boolean
  dialog: ReactNode
} {
  const mutation = useGenerateDraft()
  const { toast } = useToast()
  const [pendingReq, setPendingReq] = useState<GenerateRequest | null>(null)
  const [conflict, setConflict] = useState('')
  const onSuccessRef = useRef<((plan: PlanOut, result: GenerateResult) => void) | undefined>(
    undefined,
  )

  const run = (req: GenerateRequest) =>
    mutation.mutate(req, {
      onSuccess: (result) => {
        const { plan } = result
        setPendingReq(null)
        toast(
          draftSummary(
            plan.blocks.length,
            plan.planned_minutes,
            result.unplaced_top3,
            result.dropped_minutes,
          ),
          'ok',
        )
        onSuccessRef.current?.(plan, result)
      },
      onError: (err) => {
        if (err instanceof ApiError && err.status === 409) {
          if (isReplaceableConflict(err.message) && !req.replace) {
            setConflict(err.message)
            setPendingReq(req)
          } else {
            setPendingReq(null)
            toast(err.message, 'error')
          }
        }
      },
    })

  const generate = (
    req: GenerateRequest,
    onSuccess?: (plan: PlanOut, result: GenerateResult) => void,
  ) => {
    if (mutation.isPending) return
    onSuccessRef.current = onSuccess
    run(req)
  }

  const dialog = (
    <Dialog
      open={pendingReq !== null}
      onClose={() => setPendingReq(null)}
      title={replaceDialogTitle(conflict)}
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
      <p className="text-sm text-muted">{replaceDialogBody(conflict)}</p>
    </Dialog>
  )

  return { generate, pending: mutation.isPending, dialog }
}
