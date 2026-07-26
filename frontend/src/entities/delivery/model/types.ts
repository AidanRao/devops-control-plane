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
