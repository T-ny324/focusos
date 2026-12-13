/**
 * Viewport hooks. "Phone" is anything narrower than Tailwind's `md` (768px): the iPad in either
 * orientation and the Mac are never phones, so their layout stays the full app.
 */
import { useSyncExternalStore } from 'react'

export const PHONE_QUERY = '(max-width: 767.98px)'

export function matches(query: string): boolean {
  return typeof window !== 'undefined' && window.matchMedia(query).matches
}

export function useMediaQuery(query: string): boolean {
  return useSyncExternalStore(
    (onChange) => {
      const mq = window.matchMedia(query)
      mq.addEventListener('change', onChange)
      return () => mq.removeEventListener('change', onChange)
    },
    () => matches(query),
    () => false,
  )
}

/** True on phone-width screens, where the app shows its phone layout (tab bar, Now screen). */
export function useIsPhone(): boolean {
  return useMediaQuery(PHONE_QUERY)
}

export interface VisibleArea {
  top: number
  height: number
}

/**
 * The part of the layout viewport the user can see. iOS Safari keeps fixed elements in the layout
 * viewport when the on-screen keyboard opens, so a bottom sheet would sit under the keyboard;
 * sizing it to this area keeps its fields and buttons above the keyboard. Null when unsupported.
 */
export function visibleArea(): VisibleArea | null {
  const vv = typeof window !== 'undefined' ? window.visualViewport : null
  return vv ? { top: vv.offsetTop, height: vv.height } : null
}

let cached: VisibleArea | null = null
function snapshot(): VisibleArea | null {
  const next = visibleArea()
  if (!next) return null
  if (!cached || cached.top !== next.top || cached.height !== next.height) cached = next
  return cached
}

export function useVisibleArea(enabled: boolean): VisibleArea | null {
  const area = useSyncExternalStore(
    (onChange) => {
      const vv = window.visualViewport
      if (!enabled || !vv) return () => undefined
      vv.addEventListener('resize', onChange)
      vv.addEventListener('scroll', onChange)
      return () => {
        vv.removeEventListener('resize', onChange)
        vv.removeEventListener('scroll', onChange)
      }
    },
    snapshot,
    () => null,
  )
  return enabled ? area : null
}
