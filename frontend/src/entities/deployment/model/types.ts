export interface Deployment {
  id: string
  project_id: string
  service_id: string
  environment_name: string
  target_agent_id: string
  container_name: string
  image_tag: string
  resolved_image: string
  image_digest: string
  image_repository_id: string
  delivery_run_id?: string | null
  workflow_run_id?: string | null
  status: string
  created_at: string
  updated_at: string
  started_at?: string | null
  finished_at?: string | null
}

export interface DeploymentCreationOptions {
  git: {
    enabled: boolean
    repository_full_name: string
    repository_url: string
    connected_at?: string | null
    suggested_branches: string[]
  }
  image: {
    repository_id: string
    repository: string
    tags: Array<{
      tag: string
      created_at?: string | null
    }>
  }
  environments: string[]
}

export interface ResolvedDeploymentCodeReference {
  source: {
    type: 'branch' | 'commit'
    branch?: string | null
    commit_sha: string
    short_commit: string
    message: string
    committed_at?: string | null
  }
  environment: {
    mode: 'resolved' | 'choose'
    selected?: string | null
    candidates: string[]
  }
}

export type DeploymentRequestSource =
  | {
    type: 'git'
    reference_type: 'branch' | 'commit'
    branch?: string | null
    commit_sha: string
  }
  | {
    type: 'image'
    image_tag: string
  }

export interface CreateDeploymentResult {
  id: string
  workflowRunId: string
}
