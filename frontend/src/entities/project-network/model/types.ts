export interface ProjectNetwork {
  id: string
  project_id: string
  environment_name: string
  name: string
  docker_name: string
  driver: 'bridge'
  created_at: string
  updated_at: string
}

export interface ProjectNetworkPayload {
  name: string
  docker_name?: string
}
