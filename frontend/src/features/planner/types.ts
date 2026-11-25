/** Mirrors backend/modules/planner/schemas.py (snake_case, as the API sends it).
 * Times are wall-clock "HH:MM:SS" strings; day keys are "YYYY-MM-DD". */
export type BlockKind =
  'focus' | 'review' | 'habit' | 'admin' | 'break' | 'meal' | 'unavailable' | 'project' | 'stop'
export type BlockStatus = 'planned' | 'active' | 'done' | 'partial' | 'skipped' | 'moved'
export type PlanStatus = 'draft' | 'active' | 'closed'
export type PlanSource = 'manual' | 'rule' | 'agent' | 'chat' | 'carryover'
/** Tutor vocabulary (backend/modules/tutor/enums.py). */
export type TutorSessionMode =
  'drill_prob' | 'drill_code' | 'drill_mix' | 'learn' | 'mock' | 'review' | 'explain' | 'diagnostic'
export type SkipReason = 'tired' | 'avoided' | 'unclear' | 'interrupted' | 'other'
export type PresetKind = 'pomodoro' | 'deepwork' | 'free'

export interface BlockIn {
  id?: number | null
  start_time: string
  end_time: string
  /** Required for work kinds unless derivable from the learning track; null/omitted for break/meal/unavailable/stop. */
  track_key?: string | null
  action: string
  place?: string | null
  kind?: BlockKind
  preset?: PresetKind | null
  review_item_ids?: number[]
  est_minutes?: number | null
  /** Slug or name of a learning track. */
  learning_track?: string | null
  mode?: TutorSessionMode | null
  notes?: string | null
  optional?: boolean
  /** 1 = must do, 3 = nice to have. */
  priority?: number
  /** null/omitted keeps the existing links when editing, [] clears them. */
  topic_slugs?: string[] | null
  attempt_ids?: number[] | null
}

export interface BlockOut {
  id: number
  plan_id: number
  order: number
  start_time: string
  end_time: string
  planned_minutes: number
  track_key: string | null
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
  learning_track: string | null
  mode: TutorSessionMode | null
  notes: string | null
  optional: boolean
  priority: number
  status_note: string | null
  moved_to_block_id: number | null
  actual_start: string | null
  actual_end: string | null
  external_id: string | null
  topic_slugs: string[]
  attempt_ids: number[]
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
  summary: string | null
  work_window_start: string | null
  hard_stop: string | null
  deferred_notes: string | null
  revision: number
}

export interface PlanSave {
  day_key?: string | null
  blocks: BlockIn[]
  available_minutes?: number | null
  source?: PlanSource
  /** 409 `revision_mismatch` when the plan changed since it was loaded. */
  expected_revision?: number | null
  /** null keeps the stored value (the editor does not manage these). */
  summary?: string | null
  work_window_start?: string | null
  hard_stop?: string | null
  deferred_notes?: string | null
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
  /** Carried over to another day; counted as not done on this one. */
  moved: number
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

// --- day plans (2026-11) -------------------------------------------------------------------

export interface BlockTopicOut {
  topic_id: number
  track: string
  slug: string
  name: string
  level: number
  label: string
  archived: boolean
}

export interface BlockItemOut {
  attempt_id: number
  track: string
  topic: string
  item: string
  next_due: string
  due: boolean
  covered: boolean
}

export interface BlockTutorSessionOut {
  tutor_session_id: number
  mode: TutorSessionMode
  goal: string
  started_at: string
  ended_at: string | null
  attempts: number
}

/** A block as the Today view needs it: links resolved, window flags computed. */
export interface DayBlockOut extends BlockOut {
  topics: BlockTopicOut[]
  items: BlockItemOut[]
  tutor_sessions: BlockTutorSessionOut[]
  outside_window: boolean
  after_hard_stop: boolean
}

export interface DueItemSummary {
  attempt_id: number
  track: string
  topic: string
  item: string
  next_due: string
  days_overdue: number
}

export interface Coverage {
  due_items_total: number
  scheduled: number
  covered: number
  unscheduled: DueItemSummary[]
}

export interface Totals {
  planned_minutes: number
  done_minutes: number
  by_track: Record<string, number>
  by_kind: Record<string, number>
}

export interface EffectiveWindow {
  start: string
  end: string
  /** False when taken from prefs `plan_window`. */
  from_plan: boolean
}

/** GET /planner/day: never 404; `exists=false` when there is no plan. */
export interface DayPlanView {
  day_key: string
  exists: boolean
  is_today: boolean
  plan_id: number | null
  status: PlanStatus | null
  source: PlanSource | null
  revision: number | null
  summary: string | null
  work_window_start: string | null
  hard_stop: string | null
  deferred_notes: string | null
  available_minutes: number | null
  updated_at: string | null
  window: EffectiveWindow
  blocks: DayBlockOut[]
  current_block_id: number | null
  coverage: Coverage
  totals: Totals
  warnings: string[]
}

export type UpdatableStatus = 'planned' | 'done' | 'partial' | 'skipped'

/** PATCH /planner/blocks/{id}: only the fields sent are changed. */
export interface BlockUpdate {
  status?: UpdatableStatus | null
  status_note?: string | null
  notes?: string | null
  start_time?: string | null
  end_time?: string | null
  action?: string | null
  optional?: boolean | null
  priority?: number | null
  learning_track?: string | null
  mode?: TutorSessionMode | null
  topic_slugs?: string[] | null
  attempt_ids?: number[] | null
}

/** POST /planner/blocks/{id}/move */
export interface BlockMove {
  to_day_key: string
  start_time?: string | null
  end_time?: string | null
}

export interface MoveResult {
  original: BlockOut
  moved_to: BlockOut
}

export interface CarryOverRequest {
  from_day_key: string
  to_day_key: string
}

export interface UnmovedBlock {
  block: BlockOut
  reason: string
}

export interface CarryOverResult {
  from_day_key: string
  to_day_key: string
  moved: MoveResult[]
  unmoved: UnmovedBlock[]
  plan: PlanOut | null
}
