/**
 * Screen Wake Lock for a running session. The pure manager takes the navigator and document so it
 * can be tested with fakes; `useWakeLock` binds it to the real ones. Unsupported browsers and
 * rejected requests (low battery, hidden page) are silently ignored.
 */
import { useEffect } from 'react'

export interface WakeLockSentinelLike {
  release(): Promise<void>
  addEventListener?(type: 'release', listener: () => void): void
}

export interface NavigatorLike {
  wakeLock?: { request(type: 'screen'): Promise<WakeLockSentinelLike> }
}

export interface DocumentLike {
  visibilityState: string
  addEventListener(type: 'visibilitychange', listener: () => void): void
  removeEventListener(type: 'visibilitychange', listener: () => void): void
}

export interface WakeLockManager {
  start(): void
  stop(): void
}

export function createWakeLockManager(nav: NavigatorLike, doc: DocumentLike): WakeLockManager {
  let sentinel: WakeLockSentinelLike | null = null
  let wanted = false
  let pending = false

  const acquire = async (): Promise<void> => {
    if (!wanted || sentinel || pending || !nav.wakeLock || doc.visibilityState !== 'visible') return
    pending = true
    try {
      const next = await nav.wakeLock.request('screen')
      if (!wanted) {
        await next.release().catch(() => undefined)
        return
      }
      sentinel = next
      next.addEventListener?.('release', () => {
        if (sentinel === next) sentinel = null
      })
    } catch {
      // unsupported or refused: the screen just follows the system timeout
    } finally {
      pending = false
    }
  }
  const onVisibility = () => {
    if (doc.visibilityState === 'visible') void acquire()
  }

  return {
    start() {
      if (wanted) return
      wanted = true
      doc.addEventListener('visibilitychange', onVisibility)
      void acquire()
    },
    stop() {
      if (!wanted) return
      wanted = false
      doc.removeEventListener('visibilitychange', onVisibility)
      const held = sentinel
      sentinel = null
      held?.release().catch(() => undefined)
    },
  }
}

/** Keeps the screen awake while `active` and the page is visible. */
export function useWakeLock(active: boolean): void {
  useEffect(() => {
    if (!active || typeof navigator === 'undefined') return
    const manager = createWakeLockManager(navigator, document)
    manager.start()
    return () => manager.stop()
  }, [active])
}
