/** Mirrors backend/modules/tracks/schemas.py (snake_case, as the API sends it). */
export type PresetKind = 'pomodoro' | 'deepwork' | 'free'
export type CurriculumItemKind = 'milestone' | 'module' | 'lesson' | 'resource'
export type ItemStatus = 'todo' | 'in_progress' | 'done'
export type Tier = 1 | 2 | 3

export interface Track {
  key: string
  name: string
  tier: Tier
  weight: number
  weekly_target_minutes: number
  color: string | null
  url: string | null
  default_preset: PresetKind
  description: string | null
  active: boolean
  sort_order: number
}

/** POST /tracks — `key` (`^[a-z0-9_]+$`) and `name` required; the rest use backend defaults. */
export interface TrackCreate {
  key: string
  name: string
  tier?: Tier
  weight?: number
  weekly_target_minutes?: number
  color?: string | null
  url?: string | null
  default_preset?: PresetKind
  description?: string | null
  sort_order?: number
}

/** PATCH /tracks/{key} — partial: omit what you don't change. */
export interface TrackUpdate {
  name?: string
  tier?: Tier
  weight?: number
  weekly_target_minutes?: number
  color?: string | null
  url?: string | null
  default_preset?: PresetKind
  description?: string | null
  active?: boolean
  sort_order?: number
}

// --- curriculum (M1: TradingInterview modules on `tradinginterview`; M2: every track) ---

/** POST /tracks/items — `kind` defaults to `milestone`, `order` to 0. */
export interface CurriculumItemCreate {
  track_key: string
  title: string
  kind?: CurriculumItemKind
  order?: number
  est_minutes?: number | null
  url?: string | null
  notes?: string | null
}

/** PATCH /tracks/items/{id} — partial. `status=done` stamps completed_at and lifts pct to 100. */
export interface CurriculumItemUpdate {
  title?: string
  kind?: CurriculumItemKind
  order?: number
  est_minutes?: number | null
  url?: string | null
  notes?: string | null
  status?: ItemStatus
}

/** POST /tracks/items/{id}/progress — pct replaces, minutes accumulate, notes append `[day] text`. */
export interface CurriculumProgress {
  progress_pct: number
  minutes_added?: number
  notes?: string | null
}

export interface CurriculumItemOut {
  id: number
  track_key: string
  title: string
  kind: CurriculumItemKind
  order: number
  est_minutes: number | null
  url: string | null
  notes: string | null
  status: ItemStatus
  progress_pct: number
  time_spent_minutes: number
  completed_at: string | null
  updated_at: string
}

/** GET /tracks/progress — one per active track, in seeded order. */
export interface TrackProgress {
  track_key: string
  items_total: number
  items_done: number
  /** Fraction 0–1 = items_done / items_total (0 with no items). Not a percentage. */
  pct: number
  /** Sum of logged minutes whose day_key falls in the current ISO week. */
  minutes_this_week: number
  weekly_target_minutes: number
}

// --- projects (M2) ---

export type ProjectStatus = 'active' | 'paused' | 'done'

/** POST /tracks/projects — `status` defaults to `active`. */
export interface ProjectCreate {
  track_key: string
  name: string
  goal: string
  next_action?: string | null
  blockers?: string | null
  status?: ProjectStatus
}

/** PATCH /tracks/projects/{id} — partial; strings are stripped, blank `name` → 422. */
export interface ProjectUpdate {
  name?: string
  goal?: string
  next_action?: string | null
  blockers?: string | null
  status?: ProjectStatus
}

/** POST /tracks/projects/{id}/log — 409 when the project is done. */
export interface ProjectLogCreate {
  text: string
  minutes?: number
}

export interface ProjectLogOut {
  id: number
  project_id: number
  text: string
  minutes: number
  day_key: string
  created_at: string
}

export interface ProjectOut {
  id: number
  track_key: string
  name: string
  goal: string
  next_action: string | null
  blockers: string | null
  status: ProjectStatus
  created_at: string
  updated_at: string
  total_minutes: number
  last_entry_at: string | null
}
