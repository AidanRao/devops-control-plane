import { http, type ItemsResponse } from '@/shared/api'
import type { ProjectNetwork, ProjectNetworkPayload } from '../model/types'

export async function fetchProjectNetworks(projectId: string): Promise<ProjectNetwork[]> {
  const { data } = await http.get<ItemsResponse<ProjectNetwork>>(
    `/api/projects/${encodeURIComponent(projectId)}/networks`,
  )
  return data?.items ?? []
}

export async function createProjectNetwork(
  projectId: string,
  payload: ProjectNetworkPayload,
): Promise<ProjectNetwork[]> {
  const { data } = await http.post<ItemsResponse<ProjectNetwork>>(
    `/api/projects/${encodeURIComponent(projectId)}/networks`,
    payload,
  )
  return data?.items ?? []
}

export async function updateProjectNetwork(
  projectId: string,
  networkId: string,
  payload: ProjectNetworkPayload,
): Promise<ProjectNetwork> {
  const { data } = await http.put<ProjectNetwork>(
    `/api/projects/${encodeURIComponent(projectId)}/networks/${encodeURIComponent(networkId)}`,
    payload,
  )
  return data
}

export async function deleteProjectNetwork(projectId: string, networkId: string): Promise<void> {
  await http.delete(
    `/api/projects/${encodeURIComponent(projectId)}/networks/${encodeURIComponent(networkId)}`,
  )
}
