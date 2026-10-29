/** Display constants for the applications feature (pure: safe to import from tests). */
import type { ApplicationStage, RoleType } from './types'

export const STAGES: readonly { value: ApplicationStage; label: string }[] = [
  { value: 'researching', label: 'Researching' },
  { value: 'to_apply', label: 'To apply' },
  { value: 'applied', label: 'Applied' },
  { value: 'online_test', label: 'Online test' },
  { value: 'interview', label: 'Interview' },
  { value: 'final', label: 'Final' },
  { value: 'offer', label: 'Offer' },
  { value: 'rejected', label: 'Rejected' },
  { value: 'withdrawn', label: 'Withdrawn' },
]

export const STAGE_LABELS: Record<ApplicationStage, string> = Object.fromEntries(
  STAGES.map((s) => [s.value, s.label]),
) as Record<ApplicationStage, string>

export const ROLE_TYPES: readonly { value: RoleType; label: string }[] = [
  { value: 'quant_trader', label: 'Quant trader' },
  { value: 'quant_researcher', label: 'Quant researcher' },
  { value: 'dsp', label: 'DSP' },
  { value: 'fpga', label: 'FPGA' },
  { value: 'ai_ml', label: 'AI / ML' },
  { value: 'other', label: 'Other' },
]

export const ROLE_TYPE_LABELS: Record<RoleType, string> = Object.fromEntries(
  ROLE_TYPES.map((r) => [r.value, r.label]),
) as Record<RoleType, string>

const MUTED = 'border-border text-muted'
const ACCENT = 'border-accent/40 bg-accent/10 text-accent'
const OK = 'border-ok/40 bg-ok/10 text-ok'
const BAD = 'border-bad/40 bg-bad/10 text-bad'

export const STAGE_CLASS: Record<ApplicationStage, string> = {
  researching: MUTED,
  to_apply: MUTED,
  applied: ACCENT,
  online_test: ACCENT,
  interview: ACCENT,
  final: ACCENT,
  offer: OK,
  rejected: BAD,
  withdrawn: BAD,
}

export const PRIORITY_MARKS: Record<number, string> = { 1: '!!!', 2: '!!', 3: '!' }
