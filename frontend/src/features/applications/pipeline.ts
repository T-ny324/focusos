/** Pure pipeline logic (no React): stage movement, deadline labels, ordering, PATCH bodies. */
import type { ApplicationOut, ApplicationStage, ApplicationUpdate, RoleType } from './types'

/** Forward order of the live pipeline; rejected/withdrawn sit outside it. */
export const PIPELINE_ORDER: readonly ApplicationStage[] = [
  'researching',
  'to_apply',
  'applied',
  'online_test',
  'interview',
  'final',
  'offer',
]

export type StageDirection = 'next' | 'prev'

/** Next/previous stage, clamped at the ends. Rejected and withdrawn are terminal: unchanged. */
export function nextStage(stage: ApplicationStage, direction: StageDirection): ApplicationStage {
  const i = PIPELINE_ORDER.indexOf(stage)
  if (i === -1) return stage
  const j = direction === 'next' ? i + 1 : i - 1
  return PIPELINE_ORDER[Math.min(PIPELINE_ORDER.length - 1, Math.max(0, j))]
}

function dayNumber(key: string): number {
  const [y, m, d] = key.split('-').map(Number)
  return Math.round(Date.UTC(y, m - 1, d) / 86_400_000)
}

export interface DeadlineLabel {
  text: string
  overdue: boolean
  /** Within 3 days (inclusive of today), not overdue. */
  soon: boolean
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** Stages where the application has been sent (or is over): a deadline no longer applies. */
export const CLOSED_DEADLINE_STAGES: readonly ApplicationStage[] = [
  'applied',
  'online_test',
  'interview',
  'final',
  'offer',
  'rejected',
  'withdrawn',
]

/** "2026-11-05" → "5 Nov". */
export function shortDay(key: string): string {
  const [, m, d] = key.split('-').map(Number)
  return `${d} ${MONTHS[(m || 1) - 1]}`
}

/**
 * "in 3 d", "today", "2 d overdue"; "—" when there is no deadline. Once the application is sent
 * (applied and later) the deadline is history: muted "closed 5 Nov", never overdue.
 */
export function deadlineLabel(
  deadline: string | null,
  todayKey: string,
  stage?: ApplicationStage,
): DeadlineLabel {
  if (!deadline) return { text: '—', overdue: false, soon: false }
  if (stage && CLOSED_DEADLINE_STAGES.includes(stage)) {
    return { text: `closed ${shortDay(deadline)}`, overdue: false, soon: false }
  }
  const diff = dayNumber(deadline) - dayNumber(todayKey)
  if (diff < 0) return { text: `${-diff} d overdue`, overdue: true, soon: false }
  if (diff === 0) return { text: 'today', overdue: false, soon: true }
  return { text: `in ${diff} d`, overdue: false, soon: diff <= 3 }
}

/** Stages in which the "Applied on" date makes sense when creating directly. */
export function isSentStage(stage: ApplicationStage): boolean {
  return ['applied', 'online_test', 'interview', 'final', 'offer'].includes(stage)
}

/** "today", "1 d ago", "12 d ago" from an ISO timestamp, by local calendar day. */
export function updatedLabel(iso: string, now: Date = new Date()): string {
  const then = new Date(iso)
  if (Number.isNaN(then.getTime())) return '—'
  const a = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())
  const b = Date.UTC(then.getFullYear(), then.getMonth(), then.getDate())
  const days = Math.max(0, Math.round((a - b) / 86_400_000))
  return days === 0 ? 'today' : `${days} d ago`
}

/** priority asc, deadline asc (nulls last), updated_at desc. Returns a new array. */
export function sortApplications(apps: readonly ApplicationOut[]): ApplicationOut[] {
  return [...apps].sort((a, b) => {
    if (a.priority !== b.priority) return a.priority - b.priority
    if (a.deadline !== b.deadline) {
      if (a.deadline === null) return 1
      if (b.deadline === null) return -1
      return a.deadline < b.deadline ? -1 : 1
    }
    if (a.updated_at === b.updated_at) return 0
    return a.updated_at > b.updated_at ? -1 : 1
  })
}

/** Editable fields as plain strings, as the dialog holds them. */
export interface ApplicationForm {
  company: string
  role: string
  role_type: RoleType
  stage: ApplicationStage
  priority: number
  deadline: string
  next_action: string
  url: string
  notes: string
  /** Create only: "YYYY-MM-DD" backfill when starting in a sent stage. */
  applied_day: string
}

export function emptyForm(): ApplicationForm {
  return {
    company: '',
    role: '',
    role_type: 'other',
    stage: 'to_apply',
    priority: 2,
    deadline: '',
    next_action: '',
    url: '',
    notes: '',
    applied_day: '',
  }
}

export function formFrom(app: ApplicationOut): ApplicationForm {
  return {
    company: app.company,
    role: app.role,
    role_type: app.role_type,
    stage: app.stage,
    priority: app.priority,
    deadline: app.deadline ?? '',
    next_action: app.next_action ?? '',
    url: app.url ?? '',
    notes: app.notes ?? '',
    applied_day: app.applied_day ?? '',
  }
}

/** Minimal PATCH body: only changed fields; cleared optional fields are sent as "". */
export function toPatch(form: ApplicationForm, original: ApplicationOut): ApplicationUpdate {
  const patch: ApplicationUpdate = {}
  const company = form.company.trim()
  const role = form.role.trim()
  if (company !== original.company) patch.company = company
  if (role !== original.role) patch.role = role
  if (form.role_type !== original.role_type) patch.role_type = form.role_type
  if (form.stage !== original.stage) patch.stage = form.stage
  if (form.priority !== original.priority) patch.priority = form.priority
  const optional = ['deadline', 'next_action', 'url', 'notes'] as const
  for (const key of optional) {
    const next = form[key].trim()
    if (next !== (original[key] ?? '')) patch[key] = next
  }
  return patch
}
