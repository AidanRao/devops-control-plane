import { http, type ItemsResponse } from '@/shared/api'
import type {
  Project,
  ProjectEnvironment,
  ProjectEnvironmentPayload,
  ProjectMember,
  ProjectMemberPayload,
  ProjectPayload,
  UserSummary,
} from '../model/types'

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

export async function deleteProject(projectId: string): Promise<void> {
  await http.delete(`/api/projects/${encodeURIComponent(projectId)}`)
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

export async function fetchProjectMembers(projectId: string): Promise<ProjectMember[]> {
  const { data } = await http.get<ItemsResponse<ProjectMember>>(
    `/api/projects/${encodeURIComponent(projectId)}/members`,
  )
  return data?.items ?? []
}

export async function searchProjectMemberCandidates(
  projectId: string,
  query = '',
): Promise<UserSummary[]> {
  const { data } = await http.get<ItemsResponse<UserSummary>>(
    `/api/projects/${encodeURIComponent(projectId)}/member-candidates`,
    { params: { query, limit: 20 } },
  )
  return data?.items ?? []
}

export async function addProjectMember(
  projectId: string,
  payload: ProjectMemberPayload,
): Promise<ProjectMember> {
  const { data } = await http.post<ProjectMember>(
    `/api/projects/${encodeURIComponent(projectId)}/members`,
    payload,
  )
  return data
}

export async function updateProjectMemberRole(
  projectId: string,
  userId: string,
  role: ProjectMemberPayload['role'],
): Promise<ProjectMember> {
  const { data } = await http.patch<ProjectMember>(
    `/api/projects/${encodeURIComponent(projectId)}/members/${encodeURIComponent(userId)}`,
    { role },
  )
  return data
}

export async function removeProjectMember(projectId: string, userId: string): Promise<void> {
  await http.delete(
    `/api/projects/${encodeURIComponent(projectId)}/members/${encodeURIComponent(userId)}`,
  )
}

export async function transferProjectOwnership(
  projectId: string,
  newOwnerUserId: string,
): Promise<ProjectMember[]> {
  const { data } = await http.post<ItemsResponse<ProjectMember>>(
    `/api/projects/${encodeURIComponent(projectId)}/owner-transfer`,
    { new_owner_user_id: newOwnerUserId },
  )
  return data?.items ?? []
}
