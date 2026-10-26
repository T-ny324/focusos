import { useState } from 'react'
import { useToast } from '@/components/ui'
import { useCurrentSession } from './api'
import { DistractionDialog } from './DistractionDialog'
import { useFocusHotkey } from './hotkeys'
import { useMarkGlobalDistractionHotkey } from './presence'

/**
 * App-wide `d`: when a session is open, a tiny dialog logs a distraction without stopping the
 * timer; otherwise a toast says so. Renders nothing until pressed. Mount once in GlobalActions.
 */
export function DistractionHotkey() {
  useMarkGlobalDistractionHotkey()
  const [open, setOpen] = useState(false)
  const current = useCurrentSession()
  const { toast } = useToast()

  useFocusHotkey(
    'd',
    () => {
      if (current.data) setOpen(true)
      else toast('No session running')
    },
    'Log a distraction',
  )

  return <DistractionDialog open={open} onClose={() => setOpen(false)} />
}
