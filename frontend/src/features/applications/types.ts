/** Mirrors backend/modules/applications/schemas.py and backend/core/types.py (snake_case). */

export type ApplicationStage =
  | 'researching'
  | 'to_apply'
  | 'applied'
  | 'online_test'
  | 'interview'
  | 'final'
  | 'offer'
  | 'rejected'
  | 'withdrawn'

export type RoleType = 'quant_trader' | 'quant_researcher' | 'dsp' | 'fpga' | 'ai_ml' | 'other'

export interface ApplicationCreate {
  company: string
  role: string
  role_type?: RoleType
  stage?: ApplicationStage
  next_action?: string | null
  /** "YYYY-MM-DD" */
  deadline?: string | null
  url?: string | null
  /** 1 = top target .. 3 */
  priority?: number
  notes?: string | null
  /** "YYYY-MM-DD": backfill for applications created directly in a sent stage. */
  applied_day?: string | null
}

/** null/omitted = unchanged; "" clears next_action, deadline, url and notes. */
export interface ApplicationUpdate {
  company?: string | null
  role?: string | null
  role_type?: RoleType | null
  stage?: ApplicationStage | null
  next_action?: string | null
  deadline?: string | null
  url?: string | null
  priority?: number | null
  notes?: string | null
}

export interface ApplicationOut {
  id: number
  company: string
  role: string
  role_type: RoleType
  stage: ApplicationStage
  next_action: string | null
  deadline: string | null
  url: string | null
  priority: number
  notes: string | null
  applied_day: string | null
  created_at: string
  updated_at: string
}

export interface PipelineSummary {
  by_stage: Record<ApplicationStage, number>
  applied_today: number
  applied_this_week: number
  due_soon: ApplicationOut[]
  next_actions: ApplicationOut[]
}
