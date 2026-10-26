import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useToast } from '@/components/ui'
import { api, qs } from '@/lib/api'
import type {
  AgentName,
  AgentRunOut,
  DecideRequest,
  ProposalFilter,
  ProposalOut,
  ProviderInfo,
  RunRequest,
} from './types'

export const agentsKeys = {
  all: ['agents'] as const,
  provider: ['agents', 'provider'] as const,
  proposals: (status: ProposalFilter) => ['agents', 'proposals', status] as const,
  runs: (agent?: AgentName) => ['agents', 'runs', agent ?? 'all'] as const,
}

export function fetchProviderInfo(): Promise<ProviderInfo> {
  return api.get<ProviderInfo>('/agents/provider')
}

export function fetchProposals(status: ProposalFilter, limit = 50): Promise<ProposalOut[]> {
  return api.get<ProposalOut[]>(`/agents/proposals${qs({ status, limit })}`)
}

export function fetchRuns(agent?: AgentName, limit = 50): Promise<AgentRunOut[]> {
  return api.get<AgentRunOut[]>(`/agents/runs${qs({ agent, limit })}`)
}

export function useProviderInfo() {
  return useQuery({ queryKey: agentsKeys.provider, queryFn: fetchProviderInfo })
}

export function useProposals(
  status: ProposalFilter = 'proposed',
  options: { refetchInterval?: number } = {},
) {
  return useQuery({
    queryKey: agentsKeys.proposals(status),
    queryFn: () => fetchProposals(status),
    refetchInterval: options.refetchInterval,
  })
}

export function useRuns(agent?: AgentName) {
  return useQuery({ queryKey: agentsKeys.runs(agent), queryFn: () => fetchRuns(agent) })
}

/** Synchronous server-side; a cold local model can take ~60 s. */
export function useRunAgent() {
  const qc = useQueryClient()
  const { toastError } = useToast()
  return useMutation({
    mutationFn: (body: RunRequest) => api.post<AgentRunOut>('/agents/run', body),
    onSuccess: () => void qc.invalidateQueries({ queryKey: agentsKeys.all }),
    onError: (err) => toastError(err, 'The agent run failed'),
  })
}

export function useDecideProposal() {
  const qc = useQueryClient()
  const { toastError } = useToast()
  return useMutation({
    mutationFn: ({ id, ...body }: DecideRequest & { id: number }) =>
      api.post<ProposalOut>(`/agents/proposals/${id}/decide`, body),
    // An accepted next action inserts a plan block and may start a session.
    onSettled: () => {
      for (const key of ['agents', 'planner', 'today', 'focus']) {
        void qc.invalidateQueries({ queryKey: [key] })
      }
    },
    onError: (err) => toastError(err, 'Could not decide the proposal'),
  })
}
