import { Dialog } from '@/components/ui'
import { QuickLogForm } from './QuickLogForm'
import type { QuestionOut } from './types'

/** The quick-log form in a modal (opened by `q` anywhere). With `editing`, saves via PUT. */
export function QuickLogDialog({
  open,
  onClose,
  editing,
}: {
  open: boolean
  onClose: () => void
  editing?: QuestionOut
}) {
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={editing ? `Edit question #${editing.id}` : 'Log a question'}
      width="max-w-2xl"
    >
      <QuickLogForm key={editing?.id ?? 'new'} autoFocus editing={editing} onLogged={onClose} />
    </Dialog>
  )
}
