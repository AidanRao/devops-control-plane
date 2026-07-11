import { http } from '@/shared/api'

export interface GitHubInstallation {
  id: number
  account_login: string
  account_type: string
  repository_selection: string
}

export interface GitHubRepository {
  id: number
  full_name: string
  private: boolean
  default_branch: string
}

export async function fetchGitHubInstallUrl() {
  const { data } = await http.get<{ url: string }>('/api/github/app/install-url')
  return data.url
}

export async function fetchGitHubInstallations() {
  const { data } = await http.get<{ items: GitHubInstallation[] }>('/api/github/app/installations')
  return data.items
}

export async function fetchGitHubRepositories(installationId: number) {
  const { data } = await http.get<{ items: GitHubRepository[] }>(
    `/api/github/app/installations/${installationId}/repositories`,
  )
  return data.items
}
