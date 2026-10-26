import { useEffect, useRef, type RefObject } from 'react'

/**
 * A ref that always holds the latest render's value. `useHotkey` captures its handler once per
 * combo, so handlers that depend on state (the selected row, the loaded items) read it from here.
 */
export function useLatest<T>(value: T): RefObject<T> {
  const ref = useRef<T>(value)
  useEffect(() => {
    ref.current = value
  })
  return ref
}
