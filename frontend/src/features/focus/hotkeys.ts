import { useEffect, useRef } from 'react'
import { useHotkey, type HotkeyHandler, type HotkeyScopeName } from '@/lib/hotkeys'

export const HOTKEY_GROUP = 'Focus'

/**
 * `useHotkey` captures its handler once per registration, so a handler that closes over the
 * session would go stale after the next refetch. This keeps it pointed at the latest render.
 */
export function useFocusHotkey(
  combo: string,
  handler: HotkeyHandler,
  description: string,
  options: { enabled?: boolean; whileTyping?: boolean; scope?: HotkeyScopeName } = {},
): void {
  const latest = useRef(handler)
  useEffect(() => {
    latest.current = handler
  })
  useHotkey(combo, (e) => latest.current(e), description, { group: HOTKEY_GROUP, ...options })
}
