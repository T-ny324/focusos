import { useEffect, useRef, type RefObject } from 'react'

/**
 * A ref that always holds the latest `value`. `useHotkey` captures its handler once (it only
 * re-registers when combo/enabled change), so handlers read form state through this instead of a
 * closure that would go stale after the first keystroke.
 */
export function useLatestRef<T>(value: T): RefObject<T> {
  const ref = useRef(value)
  useEffect(() => {
    ref.current = value
  })
  return ref
}
