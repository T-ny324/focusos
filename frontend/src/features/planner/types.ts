/** Mirrors backend/modules/planner/schemas.py (snake_case, as the API sends it).
 * Times are wall-clock "HH:MM:SS" strings; day keys are "YYYY-MM-DD". */
export type BlockKind = 'focus' | 'review' | 'habit' | 'admin' | 'break'
export type BlockStatus = 'planned' | 'active' | 'done' | 'partial' | 'skipped'
export type PlanStatus = 'draft' | 'active' | 'closed'
export type PlanSource = 'manual' | 'rule' | 'agent'
export type SkipReason = 'tired' | 'avoided' | 'unclear' | 'interrupted' | 'other'
export type PresetKind = 'pomodoro' | 'deepwork' | 'free'

export interface BlockIn {
  id?: number | null
  start_time: string
  end_time: string
  track_key: string
  action: string
  place?: string | null
  kind?: BlockKind
  preset?: PresetKind | null
  review_item_ids?: number[]
  est_minutes?: number | null
}

export interface BlockOut {
  id: number
  plan_id: number
  order: number
  start_time: string
  end_time: string
  planned_minutes: number
  track_key: string
  action: string
  place: string | null
  kind: BlockKind
  preset: PresetKind | null
  status: BlockStatus
  skip_reason: SkipReason | null
  skip_note: string | null
  session_id: number | null
  actual_minutes: number | null
  review_item_ids: number[]
  implementation_intention: string
}

export interface PlanOut {
  id: number
  day_key: string
  status: PlanStatus
  source: PlanSource
  available_minutes: number
  planned_minutes: number
  blocks: BlockOut[]
  created_at: string
  updated_at: string
}

export interface PlanSave {
  day_key?: string | null
  blocks: BlockIn[]
  available_minutes?: number | null
  source?: PlanSource
}

export interface NextBlock {
  block: BlockOut | null
  starts_in_minutes: number | null
  is_overdue: boolean
}

export interface SkipRequest {
  reason: SkipReason
  note?: string | null
}

export interface SmallestNextAction {
  text: string
  minutes?: number
  start_now?: boolean
}

export interface MvdRequirement {
  label: string
  target: number
  actual: number
  met: boolean
}

export interface MvdStatus {
  day_key: string
  requirements: MvdRequirement[]
  met: boolean
}

export interface CompletionStats {
  start: string
  end: string
  planned: number
  done: number
  partial: number
  skipped: number
  completion_rate: number
  planned_minutes: number
  actual_minutes: number
  top_skip_reasons: [SkipReason, number][]
}

/** POST /planner/plan/copy */
export interface PlanCopyRequest {
  from_day_key: string
  to_day_key: string
  replace?: boolean
}

/** POST /planner/generate: rule-based draft. 409 when a draft exists (and `replace` is false) or the
 * day is already in progress; 422 for a bad window. */
export interface GenerateRequest {
  day_key?: string | null
  available_minutes?: number | null
  window_start?: string | null
  window_end?: string | null
  top3?: string[]
  replace?: boolean
}

/** POST /planner/generate result (201 new / 200 replaced). */
export interface GenerateResult {
  plan: PlanOut
  /** Top-3 items the generator couldn't fit (max 3). */
  unplaced_top3: string[]
  /** Minutes of planned work dropped to stay inside the budget. */
  dropped_minutes: number
}
