import { useState, type FormEvent } from 'react'
import { Dialog, Input, Kbd, useToast } from '@/components/ui'
import { useLogDistraction } from './api'

/**
 * One input, Enter posts, the timer is never touched. Without `sessionId` it posts to
 * /sessions/current/distractions, so the app-wide hotkey works from any page.
 */
export function DistractionDialog({
  open,
  onClose,
  sessionId,
}: {
  open: boolean
  onClose: () => void
  sessionId?: number
}) {
  const [note, setNote] = useState('')
  const log = useLogDistraction()
  const { toast } = useToast()

  const close = () => {
    setNote('')
    onClose()
  }
  const submit = (e: FormEvent) => {
    e.preventDefault()
    const text = note.trim()
    if (!text || log.isPending) return
    log.mutate(
      { session_id: sessionId, note: text },
      {
        onSuccess: () => {
          toast('Distraction logged · timer still running')
          close()
        },
      },
    )
  }

  return (
    <Dialog open={open} onClose={close} title="What pulled you away?" width="max-w-md">
      <form onSubmit={submit}>
        <Input
          autoFocus
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="e.g. checked email"
          maxLength={200}
          aria-label="Distraction"
        />
        <p className="mt-2 text-xs text-muted">
          <Kbd>enter</Kbd> logs it and gets you back. The timer keeps running.
        </p>
      </form>
    </Dialog>
  )
}
