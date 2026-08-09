import { http } from '@/shared/api'
import type { WorkflowLogPage, WorkflowRun } from '../model/types'

export async function fetchWorkflowRun(runId: string): Promise<WorkflowRun> {
  const { data } = await http.get<WorkflowRun>(
    `/api/workflow-runs/${encodeURIComponent(runId)}`,
  )
  return data
}

export async function fetchWorkflowAttemptLogs(
  attemptId: string,
  afterCursor = -1,
  limit = 200,
): Promise<WorkflowLogPage> {
  const { data } = await http.get<WorkflowLogPage>(
    `/api/workflow-node-attempts/${encodeURIComponent(attemptId)}/logs`,
    { params: { after_cursor: afterCursor, limit } },
  )
  return data
}

export async function cancelWorkflowRun(runId: string) {
  const { data } = await http.post<{ id: string, status: string }>(
    `/api/workflow-runs/${encodeURIComponent(runId)}/cancel`,
  )
  return data
}

export async function retryWorkflowRun(runId: string) {
  const { data } = await http.post<{ id: string, status: string }>(
    `/api/workflow-runs/${encodeURIComponent(runId)}/retry`,
  )
  return data
}
