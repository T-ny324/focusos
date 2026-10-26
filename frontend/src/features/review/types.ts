/** Mirrors backend/modules/review/schemas.py field-for-field (snake_case, as the API sends it). */

/** "YYYY-MM-DD" (backend/core/clock.py DayKey; 04:00 Europe/London rollover). */
export type DayKey = string
/** ISO "YYYY-Www" (backend/core/clock.py WeekKey). */
export type WeekKey = string
/** backend/core/types.py SkipReason. */
export type SkipReason = 'tired' | 'avoided' | 'unclear' | 'interrupted' | 'other'

export interface MorningPlanRequest {
  /** At most 3 raw entries (422 otherwise); the server trims and drops blanks. */
  top3: string[]
  /** 1–5. `null` clears a previously saved value (re-submits replace everything). */
  energy: number | null
}

export interface ShutdownRequest {
  /** 1–5. */
  rating: number
  /** One lesson from today; 1–500 chars, whitespace-only → 422. */
  lesson: string
  /** At most 3 raw entries; trimmed server-side. */
  top3_tomorrow: string[]
  /** Optional; blank → null. */
  notes: string | null
}

export interface DayReviewOut {
  day_key: DayKey
  /** ISO UTC timestamp, null until the morning plan is submitted. */
  morning_done_at: string | null
  top3: string[]
  energy: number | null
  /** ISO UTC timestamp, null until the shutdown is submitted. */
  shutdown_at: string | null
  rating: number | null
  lesson: string | null
  top3_tomorrow: string[]
  notes: string | null
}

// --- M3 weekly review (endpoints not mounted yet; kept so the mirror is complete) ---

export interface TrackHours {
  track_key: string
  minutes: number
  target_minutes: number
  pct: number
}

export interface WeeklySummaryOut {
  week_key: WeekKey
  start: DayKey
  end: DayKey
  focus_minutes: number
  by_track: TrackHours[]
  /** Days with any Tier 1 work (0–7). */
  tier1_days: number
  blocks_planned: number
  blocks_done: number
  completion_rate: number
  top_skip_reasons: [SkipReason, number][]
  weakest_topics: string[]
  questions_logged: number
  applications_sent: number
  habit_completion: number
  avg_day_rating: number | null
  lessons: string[]
  /** ReviewAgent narrative (M4). */
  narrative: string | null
}

export interface WeeklyTargetsRequest {
  targets_minutes: Record<string, number>
  weights: Record<string, number>
  notes: string | null
}

export interface WeeklyReviewOut {
  week_key: WeekKey
  completed_at: string | null
  summary: WeeklySummaryOut
  notes: string | null
}
