export type WorkflowStatus =
  | 'Queued'
  | 'Running'
  | 'Waiting'
  | 'Cancelling'
  | 'Cancelled'
  | 'Succeeded'
  | 'Failed'
  | 'TimedOut'

export interface WorkflowNodeAttempt {
  id: string
  attempt: number
  status: string
  failure_category?: string | null
  error_code?: string | null
  error_message?: string | null
  retryable: boolean
  execution_ref?: string | null
  log_stream_id?: string | null
  next_retry_at?: string | null
  lease_expires_at?: string | null
  heartbeat_at?: string | null
  started_at: string
  finished_at?: string | null
}

export interface WorkflowNodeRun {
  id: string
  key: string
  kind: string
  status: string
  input: Record<string, unknown>
  output: Record<string, unknown>
  dependencies: string[]
  child_workflow_run_id?: string | null
  error_code?: string | null
  error_message?: string | null
  started_at?: string | null
  finished_at?: string | null
  attempts: WorkflowNodeAttempt[]
}

export interface WorkflowRun {
  id: string
  type: string
  definition_version: number
  status: WorkflowStatus
  input: Record<string, unknown>
  output: Record<string, unknown>
  resource_type: string
  resource_id: string
  root_run_id?: string | null
  parent_run_id?: string | null
  parent_node_run_id?: string | null
  retry_of_run_id?: string | null
  error_code?: string | null
  error_message?: string | null
  cancellation_requested_at?: string | null
  cancellation_reason?: string | null
  created_at: string
  updated_at: string
  started_at?: string | null
  finished_at?: string | null
  nodes: WorkflowNodeRun[]
}

export interface WorkflowLogEvent {
  cursor: number
  producer_seq: number
  channel: string
  data: string
  metadata: Record<string, unknown>
  created_at: string
}

export interface WorkflowLogPage {
  items: WorkflowLogEvent[]
  next_cursor: number
  has_more: boolean
  complete: boolean
  truncated_before_cursor?: number | null
  reset_required: boolean
}
