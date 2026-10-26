/** Mirrors backend/modules/habits/schemas.py field-for-field (snake_case, as the API sends it). */

export type HabitCadence = 'daily' | 'weekly'

/** POST /habits body. Server defaults: cadence `daily`, target_per_week 7, sort_order 0. */
export interface HabitCreate {
  name: string
  description?: string | null
  cadence?: HabitCadence
  target_per_week?: number
  sort_order?: number
}

/** PATCH /habits/{id} body — partial; `active=false/true` sets/clears archived_at. */
export interface HabitUpdate {
  name?: string | null
  description?: string | null
  cadence?: HabitCadence | null
  target_per_week?: number | null
  sort_order?: number | null
  active?: boolean | null
}

export interface HabitOut {
  id: number
  name: string
  description: string | null
  cadence: HabitCadence
  target_per_week: number
  active: boolean
  sort_order: number
  /** ISO 8601 UTC, e.g. "2026-10-26T20:55:06.078591Z". */
  created_at: string
}

/** Streak units depend on the habit: days for a true daily habit (daily, 7/week), ISO weeks otherwise. */
export interface StreakInfo {
  habit_id: number
  current_streak: number
  longest_streak: number
  last_checked_day: string | null
  checks_this_week: number
}

export interface HabitTodayItem {
  habit: HabitOut
  checked: boolean
  streak: number
  missed_yesterday: boolean
  /** Yesterday was missed and today is still unchecked (a second miss is pending). */
  never_miss_twice_warning: boolean
}

export interface HabitsToday {
  day_key: string
  items: HabitTodayItem[]
  checked: number
  total: number
}

/** POST /habits/{id}/check body (optional); `day_key` defaults to today. */
export interface CheckRequest {
  day_key?: string | null
}

export interface HeatmapCell {
  day_key: string
  checked: boolean
}

export interface HabitHeatmap {
  habit_id: number
  weeks: number
  /** One cell per day, ascending, from the Monday (weeks − 1) weeks ago through today. */
  cells: HeatmapCell[]
  /** checks ÷ days in range on or after the habit's creation day; 0 when there are none. */
  completion_rate: number
}
