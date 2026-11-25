/** Mirrors backend/modules/tutor/schemas.py (learning tracks, topics, progress) field-for-field. */

export type TrackStatus = 'active' | 'archived'

export interface TrackOut {
  id: number
  name: string
  slug: string
  description: string | null
  colour: string | null
  icon: string | null
  status: TrackStatus
  /** Share of the overall progress (> 0). */
  weight: number
  /** The mastery level (1–4) that counts as 100 % for a topic. */
  target_level: number
  sort_order: number
  /** Priority track key (tracks module) day plans file this work under; null = none. */
  plan_track_key: string | null
  created_at: string
  archived_at: string | null
  topics_active: number
  topics_archived: number
}

export interface TrackCreate {
  name: string
  description?: string | null
  colour?: string | null
  icon?: string | null
  weight?: number
  target_level?: number
  plan_track_key?: string | null
  sort_order?: number | null
}

/** PATCH semantics: only the keys present change; `plan_track_key: null` clears it. */
export interface TrackUpdate {
  name?: string
  description?: string | null
  colour?: string | null
  icon?: string | null
  weight?: number
  target_level?: number
  plan_track_key?: string | null
  sort_order?: number
}

export interface TopicOut {
  id: number
  track_id: number
  /** The track's slug. */
  track: string
  name: string
  slug: string
  sort_order: number
  active: boolean
  archived_at: string | null
  /** The topic or its track is archived. */
  archived: boolean
  created_at: string
}

export interface TopicCreate {
  /** Track slug or name. */
  track: string
  name: string
}

export interface TopicUpdate {
  name?: string
  active?: boolean
  sort_order?: number
}

export interface TopicLevelOut {
  topic_id: number
  name: string
  slug: string
  level: number
  label: string
  attempts: number
  active: boolean
}

export interface TrackProgressOut {
  id: number
  slug: string
  name: string
  status: TrackStatus
  colour: string | null
  weight: number
  target_level: number
  sort_order: number
  /** 0–100 over active topics; null when the track has no active topics. */
  progress: number | null
  mean_level: number | null
  /** Active topics counted. */
  topics: number
  topics_seen: number
  attempts: number
  /** Active topics first, then archived ones. */
  topic_levels: TopicLevelOut[]
}

export interface ProgressOut {
  computed_at: string
  day_key: string
  /** Weight-weighted mean of the ACTIVE tracks with progress; null if none. */
  overall: number | null
  /** Active tracks first (sort order), then archived ones when requested. */
  tracks: TrackProgressOut[]
  include_archived: boolean
}
