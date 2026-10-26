/** Mirrors backend/modules/tracks/schemas.py (snake_case, as the API sends it). */
export type PresetKind = 'pomodoro' | 'deepwork' | 'free'

export interface Track {
  key: string
  name: string
  tier: 1 | 2 | 3
  weight: number
  weekly_target_minutes: number
  color: string | null
  url: string | null
  default_preset: PresetKind
  description: string | null
  active: boolean
  sort_order: number
}
