import { useState, type FormEvent, type KeyboardEvent } from 'react'
import { Button, Dialog, Field, Input, Textarea, useToast } from '@/components/ui'
import { useCreateSnapshot } from './api'

export function SaveSnapshotDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  // Remount the form on each open so the fields start empty.
  return (
    <Dialog open={open} onClose={onClose} title="Save stats snapshot" width="max-w-md">
      <SnapshotForm onClose={onClose} />
    </Dialog>
  )
}

function SnapshotForm({ onClose }: { onClose: () => void }) {
  const [label, setLabel] = useState('')
  const [note, setNote] = useState('')
  const create = useCreateSnapshot()
  const { toast, toastError } = useToast()

  const submit = (e?: FormEvent) => {
    e?.preventDefault()
    if (create.isPending) return
    create.mutate(
      { label: label.trim() || null, note: note.trim() || null },
      {
        onSuccess: () => {
          toast('Snapshot saved', 'ok')
          onClose()
        },
        onError: (err) => toastError(err, 'Could not save the snapshot'),
      },
    )
  }

  // Enter in the note (a textarea) saves too; shift+enter inserts a newline.
  const onNoteKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) submit(e)
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <Field label="Label (optional)">
        <Input
          autoFocus
          value={label}
          maxLength={80}
          placeholder="e.g. after probability sprint"
          onChange={(e) => setLabel(e.target.value)}
        />
      </Field>
      <Field
        label="Note (optional)"
        hint={
          <span className="pointer-coarse:hidden">Enter saves · shift+enter for a new line</span>
        }
      >
        <Textarea
          rows={3}
          value={note}
          maxLength={2000}
          onChange={(e) => setNote(e.target.value)}
          onKeyDown={onNoteKey}
        />
      </Field>
      <div className="flex justify-end gap-2">
        <Button type="button" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" variant="primary" disabled={create.isPending}>
          Save snapshot
        </Button>
      </div>
    </form>
  )
}
