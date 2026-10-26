import { useState } from 'react'
import { useToast } from '@/components/ui'
import { useNextBlock } from './api'
import { usePlannerHotkey } from './hotkeys'
import { SkipDialog } from './SkipDialog'
import type { BlockOut } from './types'

/** Global `k` → skip dialog for the next planned block. Mount once in app/GlobalActions. */
export function SkipBlockHotkey() {
  const next = useNextBlock()
  const { toast } = useToast()
  const [target, setTarget] = useState<BlockOut | null>(null)

  usePlannerHotkey(
    'k',
    () => {
      const block = next.data?.block
      if (block) setTarget(block)
      else toast('Nothing planned to skip')
    },
    'Skip next block',
  )

  return <SkipDialog block={target} open={target !== null} onClose={() => setTarget(null)} />
}
