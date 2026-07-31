import type { ProjectNetwork } from '@/entities/project-network'

export type BuildPlatform = 'linux/amd64' | 'linux/arm64'
export type BranchMatchOperator = 'is' | 'is_not' | 'in' | 'not_in'

export interface BranchTracking {
  enabled: boolean
  operator: BranchMatchOperator
  branches: string[]
}

export interface ServiceEnvironmentVariable {
  id?: string | null
  key: string
  value: string
  sensitive: boolean
  note?: string | null
  created_at?: string | null
  updated_at?: string | null
}

export interface ServicePortMapping {
  id?: string | null
  host_port: number
  container_port: number
  created_at?: string | null
  updated_at?: string | null
}

export interface ServiceEnvironmentPayload {
  agent_id: string
  container_base_name: string
  remark?: string | null
  ports: ServicePortMapping[]
  env: ServiceEnvironmentVariable[]
  volumes: string[]
  memory_limit_mb: number
  cpu_limit: number
  restart_policy: string
  branch_tracking: BranchTracking
}

export interface CreateServiceEnvironmentPayload {
  environment_name: string
  agent_id: string
  import_variables_from_environment_name?: string | null
}

export interface ServiceEnvironment extends ServiceEnvironmentPayload {
  id: string
  project_id: string
  service_id: string
  environment_name: string
  container_name: string
  network_ids: string[]
  networks: ProjectNetwork[]
  created_at: string
  updated_at: string
}

export interface BuildConfigPayload {
  enabled: boolean
  agent_id: string
  github_installation_id: number
  github_repository_id: number
  github_repository_full_name: string
  github_repository_connected_at?: string | null
  dockerfile_path: string
  context_dir: string
  multi_platform_enabled: boolean
  platforms: BuildPlatform[]
  timeout_minutes: number
}

export interface HealthCheckPayload {
  enabled: boolean
  port: number
  path: string
  timeout_seconds: number
  interval_seconds: number
  retries: number
}

export interface ServiceDefinitionPayload {
  name: string
  image_repository_id: string
  network_ids: string[]
  build: BuildConfigPayload
  health_check: HealthCheckPayload
}

export interface ServiceCreatePayload {
  service: ServiceDefinitionPayload
  production: ServiceEnvironmentPayload
}

export interface ComposeServiceDraft {
  service: Pick<ServiceDefinitionPayload, 'name' | 'image_repository_id'>
  production: Pick<ServiceEnvironmentPayload, 'container_base_name' | 'ports' | 'env' | 'volumes' | 'restart_policy'>
}

export interface DockerService {
  id: string
  project_id: string
  name: string
  image_repository_id: string
  image_repository: string
  network_ids: string[]
  networks: ProjectNetwork[]
  build: BuildConfigPayload
  health_check: HealthCheckPayload
  environments: ServiceEnvironment[]
  created_at: string
  updated_at: string
}

export interface ContainerPort {
  private_port: string
  type: string
  public_address: string
  public_port: string
}

export interface ContainerResourceUsage {
  cpu_percent?: number | null
  cpu_limit?: number | null
  memory_usage: string
  memory_limit: string
  memory_percent?: number | null
  disk_read_bytes?: number | null
  disk_write_bytes?: number | null
  network_rx_bytes?: number | null
  network_tx_bytes?: number | null
}

export interface ContainerResourceHistoryPoint {
  sampled_at: string
  cpu_percent?: number | null
  memory_usage: string
  memory_limit: string
  memory_percent?: number | null
  disk_read_bytes?: number | null
  disk_write_bytes?: number | null
  network_rx_bytes?: number | null
  network_tx_bytes?: number | null
}

export interface ContainerResourceHistory {
  agent_id: string
  container_name: string
  items: ContainerResourceHistoryPoint[]
}

export interface ContainerImageBuildMetadata {
  git_branch: string
  commit_sha: string
  commit_info: string
}

export interface ContainerStatus {
  agent_id: string
  container_name: string
  exists: boolean
  running: boolean
  status: string
  image: string
  command: string
  started_at: string
  finished_at: string
  restart_count: number
  env: Record<string, string>
  ports: ContainerPort[]
  resources?: ContainerResourceUsage | null
  image_build?: ContainerImageBuildMetadata | null
  sampled_at?: string | null
  data_source: 'snapshot' | 'live'
  is_stale: boolean
}

export interface ContainerLogs {
  agent_id: string
  container_name: string
  logs: string
}

export interface ContainerActionResponse {
  action: string
  agent_id: string
  container_name: string
  ok: boolean
  message: string
}
