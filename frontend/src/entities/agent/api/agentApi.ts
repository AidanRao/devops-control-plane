import { http } from '@/shared/api'
import type {
  AgentCommandHistoryItem,
  AgentCommandHistoryResponse,
  AgentInfo,
  AgentsResponse,
  UpdateAgentRemarkRequest,
  UpdateAgentRemarkResponse,
} from '../model/types'

export async function fetchAgents(): Promise<AgentInfo[]> {
  const { data } = await http.get<AgentsResponse>('/api/agents')
  return data?.agents ?? []
}

export async function updateAgentRemark(
  deviceId: string,
  remark: string,
): Promise<UpdateAgentRemarkResponse> {
  const { data } = await http.put<UpdateAgentRemarkResponse>(
    `/api/agents/${encodeURIComponent(deviceId)}/remark`,
    { remark } satisfies UpdateAgentRemarkRequest,
  )
  return data
}

export async function fetchAgentCommands(
  deviceId: string,
): Promise<AgentCommandHistoryItem[]> {
  const { data } = await http.get<AgentCommandHistoryResponse>(
    `/api/agents/${encodeURIComponent(deviceId)}/commands`,
  )
  return data?.items ?? []
}
