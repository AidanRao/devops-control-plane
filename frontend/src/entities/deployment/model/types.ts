export interface DeploymentStep {
  id: string
  deployment_id: string
  name: string
  status: string
  command: string
  stdout: string
  stderr: string
  operation_id: string
  operation_type: string
  operation_spec: Record<string, unknown>
  result_code: string
  result_message: string
  result_details: Record<string, unknown>
  started_at?: string | null
  finished_at?: string | null
  exit_code?: number | null
}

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
  status: string
  steps: DeploymentStep[]
  created_at: string
  updated_at: string
  started_at?: string | null
  finished_at?: string | null
}
