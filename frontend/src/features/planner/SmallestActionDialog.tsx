import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button, Dialog, Field, Input, useToast } from '@/components/ui'
import { useSmallestAction } from './api'
import type { BlockOut } from './types'

function SmallestBody({ block, onClose }: { block: BlockOut; onClose: () => void }) {
  const [text, setText] = useState(`First 2 minutes of: ${block.action}`)
  const [minutes, setMinutes] = useState('5')
  const [startNow, setStartNow] = useState(true)
  const smallest = useSmallestAction()
  const navigate = useNavigate()
  const { toast } = useToast()

  const mins = Number(minutes)
  const valid = text.trim() !== '' && Number.isInteger(mins) && mins >= 1 && mins <= 30

  const submit = () => {
    if (!valid || smallest.isPending) return
    smallest.mutate(
      { id: block.id, body: { text: text.trim(), minutes: mins, start_now: startNow } },
      {
        onSuccess: (b) => {
          toast(
            startNow ? `Started ${mins} min: ${b.action}` : `Added a ${mins}-minute block`,
            'ok',
          )
          onClose()
          if (startNow) navigate('/focus')
        },
      },
    )
  }

  return (
    <Dialog
      open
      onClose={onClose}
      title="What's the 2-minute version?"
      footer={
        <>
          <Button type="button" onClick={onClose}>
            Cancel
          </Button>
          <Button
            type="submit"
            form="smallest-form"
            variant="primary"
            hotkey="enter"
            disabled={!valid || smallest.isPending}
          >
            {startNow ? 'Start now' : 'Add block'}
          </Button>
        </>
      }
    >
      <form
        id="smallest-form"
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault()
          submit()
        }}
      >
        <Field label="Smallest next action">
          <Input
            autoFocus
            value={text}
            maxLength={300}
            onChange={(e) => setText(e.target.value)}
            onFocus={(e) => e.currentTarget.select()}
          />
        </Field>
        <div className="flex items-end gap-4">
          <Field label="Minutes" className="w-24">
            <Input
              type="number"
              min={1}
              max={30}
              value={minutes}
              onChange={(e) => setMinutes(e.target.value)}
            />
          </Field>
          <label className="flex items-center gap-2 pb-1.5 text-sm">
            <input
              type="checkbox"
              checked={startNow}
              onChange={(e) => setStartNow(e.target.checked)}
            />
            Start now
          </label>
        </div>
      </form>
    </Dialog>
  )
}

/** Inserts a short block before the stuck one; with "Start now" begins its timer and opens /focus. */
export function SmallestActionDialog({
  block,
  open,
  onClose,
}: {
  block: BlockOut | null
  open: boolean
  onClose: () => void
}) {
  if (!open || !block) return null
  return <SmallestBody key={block.id} block={block} onClose={onClose} />
}
