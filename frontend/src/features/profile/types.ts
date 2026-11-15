/** Mirrors backend/modules/profile/schemas.py (stats radar) field-for-field. */

export type StatSourceKind = 'tutor_area' | 'track_practice' | 'track_progress' | 'self_rating'
export type SnapshotTrigger = 'manual' | 'weekly' | 'tutor_session'

export const TUTOR_AREAS = ['Prob', 'Stats', 'Fin', 'Code'] as const
export const MIN_ACTIVE_ATTRIBUTES = 3
export const MAX_ACTIVE_ATTRIBUTES = 10

export interface StatSourceIn {
  kind: StatSourceKind
  ref: string | null
  topic_prefix: string | null
  exclude_prefix: string | null
  window_days: number | null
  weight: number
  fallback: boolean
  value: number | null
}

export interface StatSourceOut extends StatSourceIn {
  id: number
  sort_order: number
  value_day: string | null
}

export interface StatAttributeCreate {
  key: string
  name: string
  sort_order: number
  active: boolean
  sources: StatSourceIn[]
}

export interface StatAttributeUpdate {
  name: string
  sort_order: number
  active: boolean
  sources: StatSourceIn[]
}

export interface StatAttributeOut {
  id: number
  key: string
  name: string
  sort_order: number
  active: boolean
  sources: StatSourceOut[]
  created_at: string
  updated_at: string
}

export interface SourceScore {
  kind: StatSourceKind
  ref: string | null
  weight: number
  fallback: boolean
  used: boolean
  score: number | null
  confidence: number
  n: number
  basis: string
}

export interface SkillRadarAxis {
  attribute_key: string
  name: string
  /** null = no data (never 0) */
  score: number | null
  confidence: number
  basis: string
  sources: SourceScore[]
}

export interface StatsRadar {
  computed_at: string
  day_key: string
  axes: SkillRadarAxis[]
  strengths: string[]
  weaknesses: string[]
}

export interface SnapshotCreate {
  label?: string | null
  note?: string | null
}

export interface SnapshotValueOut {
  attribute_key: string
  attribute_name: string
  score: number | null
  confidence: number
  basis: string
}

export interface SnapshotOut {
  id: number
  taken_at: string
  day_key: string
  label: string | null
  note: string | null
  trigger: SnapshotTrigger
  values: SnapshotValueOut[]
}

export interface SnapshotSummary {
  id: number
  taken_at: string
  day_key: string
  label: string | null
  note: string | null
  trigger: SnapshotTrigger
  attribute_count: number
  mean_score: number | null
}

export interface HistoryPoint {
  snapshot_id: number
  /** The attribute's name as stored in that snapshot. */
  attribute_name: string
  taken_at: string
  day_key: string
  label: string | null
  trigger: SnapshotTrigger
  score: number | null
  confidence: number
}

export interface StatHistory {
  attribute_key: string
  name: string
  points: HistoryPoint[]
  current: SkillRadarAxis | null
}
