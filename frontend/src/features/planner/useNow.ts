import { useEffect, useState } from 'react'
import { nowHHMM } from './day'

/** Local wall-clock "HH:MM", re-evaluated every 30 s so the minute rolls over promptly. */
export function useNowHHMM(): string {
  const [now, setNow] = useState(() => nowHHMM(new Date()))
  useEffect(() => {
    const id = window.setInterval(() => setNow(nowHHMM(new Date())), 30_000)
    return () => window.clearInterval(id)
  }, [])
  return now
}
