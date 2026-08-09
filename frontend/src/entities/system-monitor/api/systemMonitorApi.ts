import { http } from '@/shared/api'
import type { WorkflowBacklog } from '../model/types'

export async function fetchWorkflowBacklog(): Promise<WorkflowBacklog> {
  const { data } = await http.get<WorkflowBacklog>('/api/workflow-runs/backlog')
  return data
}
