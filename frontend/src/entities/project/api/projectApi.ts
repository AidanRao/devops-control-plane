import { http, type ItemsResponse } from '@/shared/api'
import type { Project, ProjectEnvironment, ProjectEnvironmentPayload, ProjectPayload } from '../model/types'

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

export async function fetchProjectEnvironments(projectId: string): Promise<ProjectEnvironment[]> {
  const { data } = await http.get<ItemsResponse<ProjectEnvironment>>(
    `/api/projects/${encodeURIComponent(projectId)}/environments`,
  )
  return data?.items ?? []
}

export async function createProjectEnvironment(
  projectId: string,
  payload: ProjectEnvironmentPayload,
): Promise<ProjectEnvironment> {
  const { data } = await http.post<ProjectEnvironment>(
    `/api/projects/${encodeURIComponent(projectId)}/environments`,
    payload,
  )
  return data
}

export async function setDefaultProjectEnvironment(
  projectId: string,
  name: string,
): Promise<ProjectEnvironment> {
  const { data } = await http.post<ProjectEnvironment>(
    `/api/projects/${encodeURIComponent(projectId)}/environments/${encodeURIComponent(name)}/set-default`,
  )
  return data
}

export async function deleteProjectEnvironment(projectId: string, name: string): Promise<void> {
  await http.delete(
    `/api/projects/${encodeURIComponent(projectId)}/environments/${encodeURIComponent(name)}`,
  )
}
