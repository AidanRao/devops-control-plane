import { http } from '@/shared/api'
import type { CommandStatusResponse, DispatchCommandPayload } from '../model/types'

export async function dispatchCommand(
  payload: DispatchCommandPayload,
): Promise<{ task_uuid: string }> {
  const { data } = await http.post('/api/commands', payload)
  return data
}

export async function getCommandStatus(taskUuid: string): Promise<CommandStatusResponse> {
  const { data } = await http.get(`/api/commands/${taskUuid}`)
  return data
}
