import { useState } from 'react'
import { Button, Dialog, Field, Input, Select, useToast } from '@/components/ui'
import { useCreateItem } from './api'
import type { CurriculumItemKind } from './types'

const KIND_LABELS: Record<CurriculumItemKind, string> = {
  module: 'Module',
  milestone: 'Milestone',
  lesson: 'Lesson',
  resource: 'Resource',
}

/**
 * "Add item" → POST /tracks/items. With one allowed kind the selector is hidden (TradingInterview
 * modules). Enter submits. The form mounts fresh on every open, so `defaultOrder` is read then.
 */
export function AddItemDialog({
  open,
  onClose,
  trackKey,
  trackName,
  kinds,
  defaultOrder,
}: {
  open: boolean
  onClose: () => void
  trackKey: string
  trackName: string
  kinds: readonly CurriculumItemKind[]
  defaultOrder: number
}) {
  const noun = kinds.length === 1 ? KIND_LABELS[kinds[0]].toLowerCase() : 'item'
  return (
    <Dialog open={open} onClose={onClose} title={`Add ${noun} · ${trackName}`}>
      <AddForm trackKey={trackKey} kinds={kinds} defaultOrder={defaultOrder} onClose={onClose} />
    </Dialog>
  )
}

function AddForm({
  trackKey,
  kinds,
  defaultOrder,
  onClose,
}: {
  trackKey: string
  kinds: readonly CurriculumItemKind[]
  defaultOrder: number
  onClose: () => void
}) {
  const [title, setTitle] = useState('')
  const [kind, setKind] = useState<CurriculumItemKind>(kinds[0])
  const [estText, setEstText] = useState('')
  const [url, setUrl] = useState('')
  const [orderText, setOrderText] = useState(String(defaultOrder))
  const { toast } = useToast()
  const create = useCreateItem()

  const est = estText.trim() === '' ? null : Number(estText)
  const order = orderText.trim() === '' ? defaultOrder : Number(orderText)
  const valid =
    title.trim().length > 0 &&
    (est === null || (Number.isFinite(est) && est >= 0)) &&
    Number.isFinite(order)

  function submit() {
    if (create.isPending || !valid) return
    create.mutate(
      {
        track_key: trackKey,
        title: title.trim(),
        kind,
        order: Math.round(order),
        est_minutes: est === null ? null : Math.round(est),
        url: url.trim() === '' ? null : url.trim(),
      },
      {
        onSuccess: (out) => {
          toast(`Added ${KIND_LABELS[out.kind].toLowerCase()} “${out.title}”`, 'ok')
          onClose()
        },
      },
    )
  }

  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
    >
      <Field label="Title">
        <Input
          autoFocus
          maxLength={200}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder={kinds.length === 1 ? 'e.g. Options pricing basics' : 'e.g. UART in Verilog'}
        />
      </Field>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {kinds.length > 1 ? (
          <Field label="Kind">
            <Select
              value={kind}
              onChange={(e) => {
                const next = kinds.find((k) => k === e.target.value)
                if (next) setKind(next)
              }}
              options={kinds.map((k) => ({ value: k, label: KIND_LABELS[k] }))}
            />
          </Field>
        ) : null}
        <Field label="Est. minutes">
          <Input
            type="number"
            inputMode="numeric"
            min={0}
            step={5}
            value={estText}
            onChange={(e) => setEstText(e.target.value)}
            placeholder="optional"
          />
        </Field>
        <Field label="Order" hint="lower sorts first">
          <Input
            type="number"
            inputMode="numeric"
            step={1}
            value={orderText}
            onChange={(e) => setOrderText(e.target.value)}
          />
        </Field>
      </div>
      <Field label="URL">
        <Input
          type="url"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="optional · https://…"
        />
      </Field>
      <div className="flex justify-end gap-2 pt-1">
        <Button type="button" onClick={onClose}>
          Cancel
        </Button>
        <Button
          type="submit"
          variant="primary"
          disabled={create.isPending || !valid}
          hotkey="enter"
        >
          Add
        </Button>
      </div>
    </form>
  )
}
