export interface DeliveryTarget {
  environment_name: string
  status: string
  deployment_id?: string | null
  error_message: string
}

export interface DeliveryRun {
  id: string
  project_id: string
  service_id: string
  github_delivery_id: string
  git_branch: string
  commit_sha: string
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
  git_branch: string
  commit_sha: string
  commit_message: string
  github_username: string
  github_avatar_url: string
  github_profile_url: string
  pushed_at: string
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
  github_delivery_id: string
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
  taskId?: string | null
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
