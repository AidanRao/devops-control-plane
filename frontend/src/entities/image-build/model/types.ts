import type { BuildPlatform } from '@/entities/service'

export interface ImageBuildStep {
  id: string
  build_id: string
  name: string
  status: string
  command: string
  stdout: string
  stderr: string
  started_at?: string | null
  finished_at?: string | null
  exit_code?: number | null
}

export interface ImageBuildBranch {
  name: string
  commit_sha: string
  short_commit: string
}

export interface ImageBuild {
  id: string
  project_id: string
  service_id: string
  agent_id: string
  git_repository: string
  git_branch: string
  dockerfile_path: string
  build_context_dir: string
  image_tag: string
  resolved_image: string
  multi_platform_build_enabled: boolean
  build_platforms: BuildPlatform[]
  build_timeout_minutes: number
  build_number: number
  commit_sha: string
  trigger_type: string
  trigger_ref: string
  trigger_payload: Record<string, unknown>
  delivery_run_id?: string | null
  status: string
  steps: ImageBuildStep[]
  created_at: string
  updated_at: string
  started_at?: string | null
  finished_at?: string | null
}

export interface ImageBuildsResponse {
  items: ImageBuild[]
  total: number
  page: number
  page_size: number
}
