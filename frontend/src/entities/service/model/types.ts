import type { ProjectNetwork } from '@/entities/project-network'
import type { ProjectEnvironment } from '@/entities/project'

export type BuildPlatform = 'linux/amd64' | 'linux/arm64'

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

export interface DockerService {
  id: string
  project_id: string
  name: string
  default_agent_id: string
  container_name: string
  image_repository_id: string
  image_repository: string
  build_enabled: boolean
  build_agent_id: string
  github_installation_id: number
  github_repository_id: number
  github_repository_full_name: string
  default_git_branch: string
  dockerfile_path: string
  build_context_dir: string
  multi_platform_build_enabled: boolean
  build_platforms: BuildPlatform[]
  build_timeout_minutes: number
  ports: ServicePortMapping[]
  env: ServiceEnvironmentVariable[]
  volumes: string[]
  network_ids: string[]
  networks: ProjectNetwork[]
  default_environment_name: string
  project_environments: ProjectEnvironment[]
  environments: ServiceEnvironment[]
  memory_limit_mb: number
  cpu_limit: number
  restart_policy: string
  health_check_port: number
  health_check_path: string
  health_check_timeout_seconds: number
  health_check_interval_seconds: number
  health_check_retries: number
  created_at: string
  updated_at: string
}

export interface ServiceEnvironmentPayload {
  agent_id: string
  container_base_name: string
  remark?: string | null
  ports: ServicePortMapping[]
  env: ServiceEnvironmentVariable[]
  volumes: string[]
  network_ids: string[]
  memory_limit_mb: number
  cpu_limit: number
  restart_policy: string
}

export interface EnableServiceEnvironmentPayload {
  agent_id: string
  import_variables_from_environment_name?: string | null
}

export interface ServiceEnvironment extends ServiceEnvironmentPayload {
  id: string
  project_id: string
  service_id: string
  environment_name: string
  container_name: string
  enabled: boolean
  networks: ProjectNetwork[]
  created_at: string
  updated_at: string
}

export interface ServicePayload {
  name: string
  default_agent_id: string
  container_name: string
  image_repository_id: string
  build_enabled: boolean
  build_agent_id: string
  github_installation_id: number
  github_repository_id: number
  github_repository_full_name: string
  default_git_branch: string
  dockerfile_path: string
  build_context_dir: string
  multi_platform_build_enabled: boolean
  build_platforms: BuildPlatform[]
  build_timeout_minutes: number
  ports: ServicePortMapping[]
  env: ServiceEnvironmentVariable[]
  volumes: string[]
  network_ids: string[]
  memory_limit_mb: number
  cpu_limit: number
  restart_policy: string
  health_check_port: number
  health_check_path: string
  health_check_timeout_seconds: number
  health_check_interval_seconds: number
  health_check_retries: number
  environment_configs: ServiceEnvironmentConfigPayload[]
}

export type ParsedComposeServiceConfig = ServicePayload

export interface ServiceEnvironmentConfigPayload {
  environment_name: string
  enabled: boolean
  agent_id: string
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
