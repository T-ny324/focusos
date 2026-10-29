import { useState } from 'react'
import { Button, Dialog, Field, Input, Segmented, useToast } from '@/components/ui'
import type { SegmentOption } from '@/components/ui'
import { useSkipBlock } from './api'
import { usePlannerHotkey } from './hotkeys'
import { SmallestActionDialog } from './SmallestActionDialog'
import type { BlockOut, SkipReason } from './types'

const REASONS: SegmentOption<SkipReason>[] = [
  { value: 'tired', label: 'Tired', hotkey: 't' },
  { value: 'avoided', label: 'Avoided it', hotkey: 'a' },
  { value: 'unclear', label: 'Unclear task', hotkey: 'u' },
  { value: 'interrupted', label: 'Interrupted', hotkey: 'i' },
  { value: 'other', label: 'Other', hotkey: 'o' },
]

function ReasonKey({
  option,
  enabled,
  onPick,
}: {
  option: SegmentOption<SkipReason>
  enabled: boolean
  onPick: (reason: SkipReason) => void
}) {
  usePlannerHotkey(
    option.hotkey ?? '',
    () => onPick(option.value),
    `Skip reason: ${option.label}`,
    {
      enabled,
      group: 'Skip dialog',
    },
  )
  return null
}

function SkipDialogBody({ block, onClose }: { block: BlockOut; onClose: () => void }) {
  const [reason, setReason] = useState<SkipReason | null>(null)
  const [note, setNote] = useState('')
  const [skipped, setSkipped] = useState(false)
  const [smallest, setSmallest] = useState(false)
  const skip = useSkipBlock()
  const { toast } = useToast()

  const submit = () => {
    if (!reason || skip.isPending) return
    skip.mutate(
      { id: block.id, body: { reason, note: note.trim() || null } },
      {
        onSuccess: () => {
          toast(`Skipped · ${reason}`)
          setSkipped(true)
        },
      },
    )
  }

  const picking = !skipped
  usePlannerHotkey('enter', submit, 'Submit skip', {
    whileTyping: true,
    enabled: picking,
    group: 'Skip dialog',
    scope: 'modal',
  })
  usePlannerHotkey('enter', () => setSmallest(true), 'Offer the 2-minute version', {
    whileTyping: true,
    enabled: skipped && !smallest,
    group: 'Skip dialog',
    scope: 'modal',
  })

  return (
    <>
      <Dialog
        open={!smallest}
        onClose={onClose}
        title={skipped ? 'Skipped' : `Skip: ${block.action}`}
        footer={
          skipped ? (
            <>
              <Button onClick={onClose}>Done</Button>
              <Button variant="primary" hotkey="enter" onClick={() => setSmallest(true)}>
                What&apos;s the 2-minute version?
              </Button>
            </>
          ) : (
            <>
              <Button onClick={onClose}>Cancel</Button>
              <Button
                variant="primary"
                hotkey="enter"
                disabled={!reason || skip.isPending}
                onClick={submit}
              >
                Skip
              </Button>
            </>
          )
        }
      >
        {skipped ? (
          <p className="text-sm text-muted">
            Logged as <span className="text-fg">{reason}</span>. Too big to start? A 5-minute
            version still counts.
          </p>
        ) : (
          <>
            <Segmented options={REASONS} value={reason} onChange={setReason} />
            {REASONS.map((o) => (
              <ReasonKey key={o.value} option={o} enabled onPick={setReason} />
            ))}
            <Field label="Note (optional)">
              <Input
                value={note}
                maxLength={300}
                onChange={(e) => setNote(e.target.value)}
                placeholder="What got in the way?"
              />
            </Field>
            {!reason ? <p className="text-xs text-muted">Pick a reason to continue.</p> : null}
          </>
        )}
      </Dialog>
      <SmallestActionDialog block={block} open={smallest} onClose={onClose} />
    </>
  )
}

/** Honest skip: one tap (or key) for the reason, optional note, Enter submits. */
export function SkipDialog({
  block,
  open,
  onClose,
}: {
  block: BlockOut | null
  open: boolean
  onClose: () => void
}) {
  if (!open || !block) return null
  return <SkipDialogBody key={block.id} block={block} onClose={onClose} />
}
