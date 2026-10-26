/**
 * Whether the app-wide <DistractionHotkey/> is mounted. The Focus page registers its own `d`
 * only when it is not, so the `?` overlay never lists the shortcut twice.
 */
import { useEffect, useSyncExternalStore } from 'react'

let mounted = 0
const listeners = new Set<() => void>()

function notify() {
  for (const listener of listeners) listener()
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

function isMounted(): boolean {
  return mounted > 0
}

export function useMarkGlobalDistractionHotkey(): void {
  useEffect(() => {
    mounted += 1
    notify()
    return () => {
      mounted -= 1
      notify()
    }
  }, [])
}

export function useGlobalDistractionHotkeyMounted(): boolean {
  return useSyncExternalStore(subscribe, isMounted)
}
