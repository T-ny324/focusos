/** Mirrors backend/modules/agents/schemas.py field-for-field (snake_case, as the API sends it). */

export type AgentName = 'planner' | 'coach' | 'review' | 'profiler' | 'curriculum'

export type ProposalKind =
  | 'plan'
  | 'next_action'
  | 'observation'
  | 'weekly_review'
  | 'targets'
  | 'operating_manual'
  | 'curriculum'

export type ProposalStatus = 'proposed' | 'accepted' | 'rejected' | 'applied' | 'failed'

export interface AgentContext {
  day_key?: string | null
  week_key?: string | null
  block_id?: number | null
  track_key?: string | null
  goal?: string | null
  extra?: Record<string, unknown>
}

export interface ProposalOut {
  id: number
  run_id: number
  agent: AgentName
  kind: ProposalKind
  title: string
  summary: string
  payload: Record<string, unknown>
  status: ProposalStatus
  created_at: string
  decided_at: string | null
  applied_at: string | null
  error: string | null
}

export interface AgentRunOut {
  id: number
  agent: AgentName
  provider: string
  model: string | null
  prompt_version: string | null
  inputs_summary: string
  output_raw: string | null
  duration_ms: number
  error: string | null
  created_at: string
  proposal: ProposalOut | null
}

export interface RunRequest {
  agent: AgentName
  context?: AgentContext
}

export interface DecideRequest {
  accept: boolean
  edited_payload?: Record<string, unknown> | null
}

export interface ProviderInfo {
  provider: string
  model: string | null
  available: boolean
  detail: string | null
}

export type PayloadSource = 'rule' | 'llm'

export interface NextActionPayload {
  block_id: number
  text: string
  minutes: number
  start_now: boolean
  source: PayloadSource
}

export interface ObservationPayload {
  text: string
  facts: Record<string, unknown>
  source: PayloadSource
}

/** 'all' is a filter value only (`GET /proposals?status=all`). */
export type ProposalFilter = ProposalStatus | 'all'
