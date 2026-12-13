import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Button, Card, Segmented } from '@/components/ui'
import { api } from '@/lib/api'
import { useHotkey } from '@/lib/hotkeys'
import { todayKey } from '@/lib/time'
import { useDecideProposal, useProposals, useProviderInfo, useRunAgent } from './api'
import { ProposalCard } from './ProposalCard'
import { RunLog } from './RunLog'
import type { ProposalFilter } from './types'

const FILTERS: ProposalFilter[] = ['proposed', 'accepted', 'applied', 'rejected', 'failed', 'all']

function ProviderCard() {
  const q = useProviderInfo()
  const p = q.data
  return (
    <Card title="Provider">
      {q.isLoading ? <p className="text-sm text-muted">Loading…</p> : null}
      {q.isError ? <p className="text-sm text-bad">Could not read provider status.</p> : null}
      {p ? (
        <div className="space-y-1 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`inline-block h-2 w-2 rounded-full ${p.available ? 'bg-ok' : p.provider === 'none' ? 'bg-muted' : 'bg-bad'}`}
              aria-hidden
            />
            <span className="font-medium">{p.provider}</span>
            <span className="text-muted">{p.model ?? 'no model'}</span>
            <span className="text-xs text-muted">{p.available ? 'available' : 'unavailable'}</span>
          </div>
          {p.detail ? <p className="text-xs text-muted">{p.detail}</p> : null}
        </div>
      ) : null}
      <p className="mt-2 text-xs text-muted">
        <code>none</code> is the deterministic baseline: rule-based suggestions, no model call.
      </p>
    </Card>
  )
}

function AskCoachCard() {
  const health = useQuery({
    queryKey: ['health'],
    queryFn: () => api.get<{ day_key: string }>('/health'),
  })
  const run = useRunAgent()
  const dayKey = health.data?.day_key ?? todayKey()
  return (
    <Card title="Ask the Coach">
      <div className="flex flex-wrap items-center gap-3">
        <Button
          variant="primary"
          disabled={run.isPending}
          onClick={() => run.mutate({ agent: 'coach', context: { day_key: dayKey } })}
        >
          Observation for today
        </Button>
        {run.isPending ? (
          <span className="flex items-center gap-2 text-xs text-muted" role="status">
            <span className="h-3 w-3 animate-spin rounded-full border-2 border-border border-t-accent" />
            Running. A cold local model can take up to ~60 s.
          </span>
        ) : null}
      </div>
      {run.data ? (
        <div className="mt-3">
          {run.data.proposal ? (
            <ProposalCard proposal={run.data.proposal} />
          ) : (
            <p className="text-sm text-muted">
              The run produced no proposal{run.data.error ? `: ${run.data.error}` : '.'}
            </p>
          )}
        </div>
      ) : null}
    </Card>
  )
}

function ProposalsCard() {
  const [filter, setFilter] = useState<ProposalFilter>('proposed')
  const [sel, setSel] = useState(0)
  const decide = useDecideProposal()
  const list = useProposals(filter, { refetchInterval: filter === 'proposed' ? 10_000 : undefined })
  const all = useProposals('all')
  const items = list.data ?? []
  const proposed = filter === 'proposed' ? items : []

  const counts: Record<string, number> = {}
  for (const p of all.data ?? []) counts[p.status] = (counts[p.status] ?? 0) + 1
  const countOf = (f: ProposalFilter) =>
    all.data ? (f === 'all' ? all.data.length : (counts[f] ?? 0)) : null

  const index = Math.min(sel, Math.max(0, proposed.length - 1))

  const state = useRef({ proposed, index })
  useEffect(() => {
    state.current = { proposed, index }
  })
  const act = (accept: boolean) => {
    const p = state.current.proposed[state.current.index]
    if (p) decide.mutate({ id: p.id, accept })
  }
  useHotkey('a', () => act(true), 'Accept selected (default first) proposal', { group: 'Agents' })
  useHotkey('r', () => act(false), 'Reject selected (default first) proposal', { group: 'Agents' })
  useHotkey(
    'j',
    () => setSel((i) => Math.min(i + 1, state.current.proposed.length - 1)),
    'Next proposal',
    { group: 'Agents' },
  )
  useHotkey('k', () => setSel((i) => Math.max(i - 1, 0)), 'Previous proposal', { group: 'Agents' })

  const filterPicker = (
    <Segmented
      value={filter}
      onChange={(f) => {
        setFilter(f)
        setSel(0)
      }}
      options={FILTERS.map((f) => {
        const n = countOf(f)
        return { value: f, label: n === null ? f : `${f} ${n}` }
      })}
    />
  )

  return (
    <Card title="Proposals" action={<div className="hidden sm:block">{filterPicker}</div>}>
      <div className="mb-3 overflow-x-auto sm:hidden">{filterPicker}</div>
      {list.isLoading ? <p className="text-sm text-muted">Loading…</p> : null}
      {!list.isLoading && items.length === 0 ? (
        <p className="text-sm text-muted">Nothing here.</p>
      ) : null}
      <div className="space-y-2">
        {items.map((p, i) => (
          <ProposalCard key={p.id} proposal={p} selected={filter === 'proposed' && i === index} />
        ))}
      </div>
      {proposed.length > 0 ? (
        <p className="mt-2 text-xs text-muted pointer-coarse:hidden">
          <kbd>a</kbd> accepts and <kbd>r</kbd> rejects the highlighted one (first by default);{' '}
          <kbd>j</kbd>/<kbd>k</kbd> move the highlight.
        </p>
      ) : null}
    </Card>
  )
}

export function AgentsPage() {
  return (
    <div className="space-y-4">
      <header>
        <h1 className="text-xl font-semibold">Agents</h1>
        <p className="text-xs text-muted">
          Proposals are suggestions; nothing is applied until you accept. Every run is logged below.
        </p>
      </header>
      <div className="grid gap-4 md:grid-cols-2">
        <ProviderCard />
        <AskCoachCard />
      </div>
      <ProposalsCard />
      <RunLog />
    </div>
  )
}
