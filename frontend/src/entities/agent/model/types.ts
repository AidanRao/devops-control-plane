export interface AgentInfo {
  device_id: string
  online: boolean
  hasDeviceToken: boolean
  lastHeartbeat?: string | null
  remark?: string | null
  cpuPercent?: number | null
  memPercent?: number | null
  memUsed?: number | null
  memTotal?: number | null
  osFamily: 'linux' | 'darwin' | 'windows' | 'unknown'
  osName: string
  osVersion: string
  kernelVersion: string
  architecture: string
}

export interface AgentsResponse {
  agents: AgentInfo[]
}

export interface AgentCommandHistoryItem {
  task_uuid: string
  command: string
  status: string
  exitCode?: number | null
  createdAt: string
  stdout?: string | null
  stderr?: string | null
}

export interface AgentCommandHistoryResponse {
  device_id: string
  items: AgentCommandHistoryItem[]
}

export interface UpdateAgentRemarkRequest {
  remark: string
}

export interface UpdateAgentRemarkResponse {
  device_id: string
  remark?: string | null
}
