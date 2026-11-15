/** Preferences are a key → JSON map (backend/core/prefs.py, seeded from seed/prefs.yaml). */
export type WeekdayKey = 'mon' | 'tue' | 'wed' | 'thu' | 'fri' | 'sat' | 'sun'
export type TierKey = '1' | '2' | '3'
export type PresetKind = 'pomodoro' | 'deepwork' | 'free'
/** Mirrors backend/core/types.py QuestionKind. */
export type QuestionKind = 'probability' | 'brainteaser' | 'leetcode'
export type Theme = 'dark' | 'light'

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
  budget_minutes: Record<WeekdayKey, number>
  presets: Presets
  default_preset_by_tier: Record<TierKey, PresetKind>
  tier_weights: Record<TierKey, number>
  tier3_protected_minutes: number
  minimum_viable_day: MinimumViableDay
  daily_focus_target_minutes: number
  /** Daily applications quota used by the planner's draft generator (M2). */
  applications_per_day: number
  week_start: string
  theme: Theme
  /** Take a stats-radar snapshot when a tutor session ends (profile module). */
  stats_snapshot_on_tutor_session: boolean
}

export interface PrefOut<T = unknown> {
  key: string
  value: T
  updated_at: string
}

/** GET /api/health (backend/main.py). */
export interface Health {
  ok: boolean
  version: string
  day_key: string
  env: string
  llm_provider: string
}

/** GET /api/modules (backend/main.py). */
export interface ModuleInfo {
  name: string
  milestone: string
  implemented: boolean
}
