import type { PayloadSource, ProposalOut, ProposalStatus } from './types'

/** The human-readable body of a proposal: `payload.text`, else the summary. */
export function proposalText(p: Pick<ProposalOut, 'payload' | 'summary'>): string {
  const text = p.payload.text
  return typeof text === 'string' && text.trim() ? text : p.summary
}

/** `edited_payload` replaces the whole payload, so keep every other field and swap only `text`. */
export function withEditedText(
  payload: Record<string, unknown>,
  text: string,
): Record<string, unknown> {
  return { ...payload, text }
}

/** 'rule' | 'llm' when the payload says so, else null. */
export function payloadSource(payload: Record<string, unknown>): PayloadSource | null {
  const s = payload.source
  return s === 'rule' || s === 'llm' ? s : null
}

/** "just now", "3 min ago", "2 h ago", "4 d ago"; falls back to the date for older / future times. */
export function relativeTime(iso: string, now: Date | number = new Date()): string {
  const then = new Date(iso).getTime()
  const nowMs = typeof now === 'number' ? now : now.getTime()
  if (Number.isNaN(then)) return iso
  const sec = Math.round((nowMs - then) / 1000)
  if (sec < -60) return new Date(then).toISOString().slice(0, 10)
  if (sec < 45) return 'just now'
  const min = Math.round(sec / 60)
  if (min < 60) return `${min} min ago`
  const h = Math.round(min / 60)
  if (h < 24) return `${h} h ago`
  const d = Math.round(h / 24)
  if (d < 30) return `${d} d ago`
  return new Date(then).toISOString().slice(0, 10)
}

export type StatusTone = 'ok' | 'warn' | 'bad' | 'muted'

export function statusTone(status: ProposalStatus): StatusTone {
  switch (status) {
    case 'applied':
      return 'ok'
    case 'proposed':
    case 'accepted':
      return 'warn'
    case 'failed':
      return 'bad'
    case 'rejected':
      return 'muted'
  }
}

/** Trim to `max` characters with an ellipsis. */
export function truncate(s: string, max: number): string {
  return s.length > max ? `${s.slice(0, max - 1)}…` : s
}
