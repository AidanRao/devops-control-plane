export interface CommandResultSummary {
  agent_id: string
  status: string
  exitCode?: number | null
  stdout?: string | null
  stderr?: string | null
}

export interface CommandStatusResponse {
  task_uuid: string
  status: string
  results: CommandResultSummary[]
}

export interface DispatchCommandPayload {
  command: string
  workDir?: string
  timeoutSeconds?: number
  targets?: string[]
  idempotencyKey?: string
}
