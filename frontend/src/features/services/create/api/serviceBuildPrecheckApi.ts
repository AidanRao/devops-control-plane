import { http } from '@/shared/api'
import type { BuildPlatform } from '@/entities/service'

export interface BuildPrecheckRequest {
  agent_id: string
  github_installation_id: number
  github_repository_id: number
  github_repository_full_name: string
  git_ref: string
  dockerfile_path: string
  build_context_dir: string
  multi_platform_enabled: boolean
  platforms: BuildPlatform[]
}

export interface BuildPrecheckItem {
  key: string
  status: 'Pending' | 'Running' | 'Succeeded' | 'Failed' | 'Skipped'
  message: string
}

export interface BuildPrecheckGroup {
  key: 'agent' | 'git' | 'build'
  status: 'Pending' | 'Running' | 'Succeeded' | 'Failed'
  items: BuildPrecheckItem[]
}

export interface BuildPrecheck {
  id: string
  status: 'Pending' | 'Running' | 'Succeeded' | 'Failed'
  input: BuildPrecheckRequest
  groups: BuildPrecheckGroup[]
}

export async function startBuildPrecheck(
  projectId: string,
  payload: BuildPrecheckRequest,
): Promise<BuildPrecheck> {
  const { data } = await http.post<BuildPrecheck>(
    `/api/projects/${encodeURIComponent(projectId)}/service-build-prechecks`,
    payload,
  )
  return data
}

export async function fetchBuildPrecheck(projectId: string, id: string): Promise<BuildPrecheck> {
  const { data } = await http.get<BuildPrecheck>(
    `/api/projects/${encodeURIComponent(projectId)}/service-build-prechecks/${encodeURIComponent(id)}`,
  )
  return data
}
