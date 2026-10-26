/** Time helpers mirroring backend/core/clock.py (local time; the server is the source of truth). */

export const DEFAULT_ROLLOVER_HOUR = 4

/** "YYYY-MM-DD" for a Date in local time, with the day rollover (default 04:00). */
export function dayKeyFor(date: Date, rolloverHour = DEFAULT_ROLLOVER_HOUR): string {
  const d = new Date(date)
  if (d.getHours() < rolloverHour) d.setDate(d.getDate() - 1)
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

export function todayKey(rolloverHour = DEFAULT_ROLLOVER_HOUR): string {
  return dayKeyFor(new Date(), rolloverHour)
}

/** 125 → "2h 05m"; 45 → "45m"; 0 → "0m". */
export function formatMinutes(minutes: number): string {
  const m = Math.max(0, Math.round(minutes))
  const h = Math.floor(m / 60)
  const rest = m % 60
  if (h === 0) return `${rest}m`
  return `${h}h ${String(rest).padStart(2, '0')}m`
}

/** 1500 → "25:00"; 3661 → "1:01:01". */
export function formatClock(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds))
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = s % 60
  const mm = String(m).padStart(2, '0')
  const ss = String(sec).padStart(2, '0')
  return h > 0 ? `${h}:${mm}:${ss}` : `${mm}:${ss}`
}

/** "2026-10-26" → "Mon 26 Oct". */
export function formatDayKey(dayKey: string): string {
  const [y, m, d] = dayKey.split('-').map(Number)
  const date = new Date(y, m - 1, d)
  return date.toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' })
}

/** "09:30" → minutes since midnight (570). */
export function parseHHMM(value: string): number {
  const [h, m] = value.split(':').map(Number)
  return h * 60 + (m || 0)
}

export function toHHMM(minutes: number): string {
  const m = ((minutes % 1440) + 1440) % 1440
  return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`
}
