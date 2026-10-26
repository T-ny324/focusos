/** Preferences are a key → JSON map (backend/core/prefs.py, seeded from seed/prefs.yaml). */
export interface Presets {
  pomodoro: { work: number; break: number }
  deepwork: { work: number; break: number }
}

export interface MinimumViableDay {
  questions: Record<string, number>
  habits_all: boolean
  focus_minutes: number
}

export interface Prefs {
  wake_time: string
  sleep_time: string
  plan_window: { start: string; end: string }
  shutdown_time: string
  budget_minutes: Record<'mon' | 'tue' | 'wed' | 'thu' | 'fri' | 'sat' | 'sun', number>
  presets: Presets
  default_preset_by_tier: Record<'1' | '2' | '3', 'pomodoro' | 'deepwork' | 'free'>
  tier_weights: Record<'1' | '2' | '3', number>
  tier3_protected_minutes: number
  minimum_viable_day: MinimumViableDay
  daily_focus_target_minutes: number
  week_start: string
  theme: 'dark' | 'light'
}

export interface PrefOut<T = unknown> {
  key: string
  value: T
  updated_at: string
}
