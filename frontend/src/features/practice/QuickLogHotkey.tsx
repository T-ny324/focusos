import { useState } from 'react'
import { useHotkey } from '@/lib/hotkeys'
import { QuickLogDialog } from './QuickLogDialog'

/** Global `q` → quick-log dialog. Renders nothing until opened; mount once in app/GlobalActions. */
export function QuickLogHotkey() {
  const [open, setOpen] = useState(false)
  useHotkey('q', () => setOpen(true), 'Log a question', { group: 'Practice' })
  return <QuickLogDialog open={open} onClose={() => setOpen(false)} />
}
