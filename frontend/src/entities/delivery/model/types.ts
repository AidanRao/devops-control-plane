export interface DeliveryTarget {
  environment_name: string
  status: string
  deployment_id?: string | null
  error_message: string
}

export interface GitHubUserMetadata {
  login: string
  avatar_url: string
  profile_url: string
}

export interface CommitAuthorMetadata {
  name: string
  email: string
  username: string
}

export interface GitHubMetadata {
  github_user: GitHubUserMetadata
  commit_author: CommitAuthorMetadata
}

export interface GitDeliverySource {
  type: 'git'
  reference_type: 'branch' | 'commit'
  branch?: string | null
  commit_sha: string
  message: string
  github_metadata: GitHubMetadata
}

export interface ImageDeliverySource {
  type: 'image'
  repository_id: string
  repository: string
  short_repository: string
  tag: string
  digest: string
}

export type DeliverySource = GitDeliverySource | ImageDeliverySource

export interface DeliveryRun {
  id: string
  project_id: string
  service_id: string
  trigger_id: string
  source: DeliverySource
  pushed_at: string
  status: string
  image_build_id?: string | null
  trigger_payload: Record<string, unknown>
  error_message: string
  targets: DeliveryTarget[]
  created_at: string
  updated_at: string
  started_at?: string | null
  finished_at?: string | null
}

export type DeliveryRecordStatus = 'Ready' | 'Error' | 'Running' | 'Pending' | 'Canceled'
export type DeliveryRecordTriggerType = 'push' | 'manual' | 'redeploy' | 'rollback'

export interface DeliveryRecord {
  id: string
  delivery_run_id: string
  deployment_id?: string | null
  image_build_id?: string | null
  project_id: string
  service_id: string
  environment: string
  status: DeliveryRecordStatus
  duration_seconds?: number | null
  source: DeliverySource
  trigger_type: DeliveryRecordTriggerType
  source_delivery_target_id?: string | null
  pushed_at: string
  image_repository: string
  image_tag: string
  image_digest: string
  deployed_at?: string | null
  error_message: string
}

export interface DeliveryRecordFacets {
  branches: string[]
  environments: string[]
  statuses: DeliveryRecordStatus[]
}

export interface DeliveryRecordPage {
  items: DeliveryRecord[]
  total: number
  page: number
  page_size: number
  facets: DeliveryRecordFacets
}

export interface DeliverySnapshot {
  snapshot_version: number
  captured_at?: string | null
  service: Record<string, any>
  environment: Record<string, any>
}

export interface DeliveryRecordDetail extends DeliveryRecord {
  workflow_run_id: string
  trigger_id: string
  snapshot: DeliverySnapshot
  build?: import('@/entities/image-build').ImageBuild | null
  deployment?: import('@/entities/deployment').Deployment | null
  build_reused: boolean
  actions_locked: boolean
  build_waiting_reason: string
  deployment_waiting_reason: string
}

export type RedeployImageStrategy = 'rebuild' | 'reuse_existing'

export interface RedeployDeliveryRecordResult {
  id: string
  workflowRunId: string
}

export type RollbackConfigStrategy = 'latest' | 'target'

export interface RollbackReleaseSummary {
  id: string
  environment: string
  source: DeliverySource
  image_repository: string
  image_tag: string
  image_digest: string
  deployed_at?: string | null
}

export interface RollbackPreview {
  allowed: boolean
  disabled_reason: string
  validation_pending: boolean
  environment: string
  current?: RollbackReleaseSummary | null
  target: RollbackReleaseSummary
}

export interface DeliveryRecordFilters {
  page?: number
  pageSize?: number
  branches?: string[]
  environments?: string[]
  statuses?: DeliveryRecordStatus[]
  pushedFrom?: string
  pushedTo?: string
}
