import { useCallback, useEffect, useState } from 'react'

/**
 * A 1 s-tick stopwatch for the quick-log form. `start` is a no-op while running (so repeated
 * focus events don't reset it); `restart` zeroes it and keeps running; `stop` clears it.
 */
export function useStopwatch() {
  const [startedAt, setStartedAt] = useState<number | null>(null)
  const [now, setNow] = useState(0)

  useEffect(() => {
    if (startedAt === null) return
    const id = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(id)
  }, [startedAt])

  const elapsedSeconds =
    startedAt === null ? 0 : Math.max(0, Math.floor((Math.max(now, startedAt) - startedAt) / 1000))

  const start = useCallback(() => {
    const t = Date.now()
    setStartedAt((s) => s ?? t)
    setNow(t)
  }, [])
  const restart = useCallback(() => {
    const t = Date.now()
    setStartedAt(t)
    setNow(t)
  }, [])
  const stop = useCallback(() => setStartedAt(null), [])

  return { running: startedAt !== null, elapsedSeconds, start, restart, stop }
}
