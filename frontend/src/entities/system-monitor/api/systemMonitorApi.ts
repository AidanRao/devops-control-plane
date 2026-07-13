import { http } from '@/shared/api'
import type { TaskBacklog } from '../model/types'

export async function fetchTaskBacklog(): Promise<TaskBacklog> {
  const { data } = await http.get<TaskBacklog>('/api/tasks/backlog')
  return data
}
