import { http, type ItemsResponse } from '@/shared/api'
import type { Project, ProjectPayload } from '../model/types'

export async function fetchProjects(): Promise<Project[]> {
  const { data } = await http.get<ItemsResponse<Project>>('/api/projects')
  return data?.items ?? []
}

export async function createProject(payload: ProjectPayload): Promise<Project> {
  const { data } = await http.post<Project>('/api/projects', payload)
  return data
}

export async function updateProject(projectId: string, payload: ProjectPayload): Promise<Project> {
  const { data } = await http.put<Project>(`/api/projects/${encodeURIComponent(projectId)}`, payload)
  return data
}

export async function fetchProject(projectId: string): Promise<Project> {
  const { data } = await http.get<Project>(`/api/projects/${encodeURIComponent(projectId)}`)
  return data
}
