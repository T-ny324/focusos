import type { ItemStatus } from './types'

const STYLE: Record<ItemStatus, { label: string; className: string }> = {
  todo: { label: 'todo', className: 'text-muted' },
  in_progress: { label: 'in progress', className: 'text-warn' },
  done: { label: 'done', className: 'text-ok' },
}

export function StatusPill({ status }: { status: ItemStatus }) {
  const s = STYLE[status]
  return <span className={`text-[11px] uppercase tracking-wider ${s.className}`}>{s.label}</span>
}
