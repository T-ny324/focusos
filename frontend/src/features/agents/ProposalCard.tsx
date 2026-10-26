import { useState } from 'react'
import { Button, Input } from '@/components/ui'
import { useDecideProposal } from './api'
import { payloadSource, proposalText, relativeTime, statusTone, withEditedText } from './proposals'
import type { StatusTone } from './proposals'
import type { ProposalOut } from './types'

const toneClass: Record<StatusTone, string> = {
  ok: 'border-ok/50 text-ok',
  warn: 'border-warn/50 text-warn',
  bad: 'border-bad/50 text-bad',
  muted: 'border-border text-muted',
}

export function StatusPill({ status }: { status: ProposalOut['status'] }) {
  return (
    <span className={`rounded-full border px-2 py-0.5 text-xs ${toneClass[statusTone(status)]}`}>
      {status}
    </span>
  )
}

export function ProposalCard({
  proposal,
  compact = false,
  selected = false,
}: {
  proposal: ProposalOut
  compact?: boolean
  /** Highlight (keyboard selection on the Agents page). */
  selected?: boolean
}) {
  const decide = useDecideProposal()
  const [editing, setEditing] = useState(false)
  const text = proposalText(proposal)
  const [draft, setDraft] = useState(text)
  const source = payloadSource(proposal.payload)
  const proposed = proposal.status === 'proposed'
  const busy = decide.isPending

  const accept = (edited?: string) => {
    const body =
      edited !== undefined && edited.trim() !== text
        ? { edited_payload: withEditedText(proposal.payload, edited.trim()) }
        : {}
    decide.mutate({ id: proposal.id, accept: true, ...body })
  }

  return (
    <article
      className={`rounded-md border bg-panel-2 ${compact ? 'p-2' : 'p-3'} ${
        selected ? 'border-accent' : 'border-border'
      }`}
    >
      <div className="flex flex-wrap items-center gap-x-2 text-xs text-muted">
        <span>
          {proposal.agent} · {proposal.kind}
          {source ? ` · ${source}` : ''} · {relativeTime(proposal.created_at)}
        </span>
        {!proposed ? <StatusPill status={proposal.status} /> : null}
      </div>
      <p className={`whitespace-pre-wrap text-sm ${compact ? 'mt-1' : 'mt-1.5'}`}>{text}</p>
      {proposal.error ? <p className="mt-1 text-xs text-bad">{proposal.error}</p> : null}
      {proposed ? (
        <div className={`flex flex-wrap items-center gap-2 ${compact ? 'mt-1.5' : 'mt-2.5'}`}>
          {editing ? (
            <Input
              autoFocus
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && draft.trim()) accept(draft)
                if (e.key === 'Escape') setEditing(false)
              }}
              aria-label="Edited text"
              className="min-w-48 flex-1"
            />
          ) : null}
          <Button
            variant="primary"
            disabled={busy || (editing && !draft.trim())}
            onClick={() => accept(editing ? draft : undefined)}
          >
            Accept
          </Button>
          <Button disabled={busy} onClick={() => decide.mutate({ id: proposal.id, accept: false })}>
            Reject
          </Button>
          {proposal.kind === 'next_action' ? (
            <Button
              disabled={busy}
              onClick={() => {
                setDraft(text)
                setEditing((v) => !v)
              }}
            >
              {editing ? 'Cancel edit' : 'Edit'}
            </Button>
          ) : null}
        </div>
      ) : null}
    </article>
  )
}
