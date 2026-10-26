import { useEffect, useRef } from 'react'
import { useHotkey, type HotkeyHandler } from '@/lib/hotkeys'

export const HOTKEY_GROUP = 'Planner'

/** `useHotkey` captures its handler once; this keeps it pointed at the latest render. */
export function usePlannerHotkey(
  combo: string,
  handler: HotkeyHandler,
  description: string,
  options: { enabled?: boolean; whileTyping?: boolean; group?: string } = {},
): void {
  const latest = useRef(handler)
  useEffect(() => {
    latest.current = handler
  })
  useHotkey(combo, (e) => latest.current(e), description, { group: HOTKEY_GROUP, ...options })
}
