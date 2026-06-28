import http from './http'

export type BuildPlatform = 'linux/amd64' | 'linux/arm64'

export interface Project {
  id: string
  name: string
  description: string
  created_at: string
  updated_at: string
}

export interface ProjectPayload {
  name: string
  description: string
}

export interface ProjectNetwork {
  id: string
  project_id: string
  name: string
  docker_name: string
  driver: 'bridge'
  created_at: string
  updated_at: string
}

export interface ProjectNetworkPayload {
  name: string
  docker_name: string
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
  git_repository: string
  default_git_branch: string
  dockerfile_path: string
  build_context_dir: string
  multi_platform_build_enabled: boolean
  build_platforms: BuildPlatform[]
  build_timeout_minutes: number
  ports: string[]
  env: Record<string, string>
  volumes: string[]
  network_ids: string[]
  networks: ProjectNetwork[]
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

export interface ServicePayload {
  name: string
  default_agent_id: string
  container_name: string
  image_repository_id: string
  build_enabled: boolean
  build_agent_id: string
  git_repository: string
  default_git_branch: string
  dockerfile_path: string
  build_context_dir: string
  multi_platform_build_enabled: boolean
  build_platforms: BuildPlatform[]
  build_timeout_minutes: number
  ports: string[]
  env: Record<string, string>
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
}

export type ParsedComposeServiceConfig = ServicePayload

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
  target_agent_id: string
  container_name: string
  image_tag: string
  resolved_image: string
  status: string
  steps: DeploymentStep[]
  created_at: string
  updated_at: string
  started_at?: string | null
  finished_at?: string | null
}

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

export interface ImageBuild {
  id: string
  project_id: string
  service_id: string
  agent_id: string
  git_repository: string
  git_branch: string
  build_context_dir: string
  image_tag: string
  resolved_image: string
  multi_platform_build_enabled: boolean
  build_platforms: BuildPlatform[]
  build_timeout_minutes: number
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

export interface CreatedTask {
  id: string
}

export interface ContainerPort {
  private_port: string
  type: string
  public_address: string
  public_port: string
}

export interface ContainerResourceUsage {
  cpu_percent?: number | null
  memory_usage: string
  memory_limit: string
  memory_percent?: number | null
}

export interface ContainerResourceHistoryPoint {
  sampled_at: string
  cpu_percent?: number | null
  memory_usage: string
  memory_limit: string
  memory_percent?: number | null
}

export interface ContainerResourceHistory {
  agent_id: string
  container_name: string
  items: ContainerResourceHistoryPoint[]
}

export interface ContainerStatus {
  agent_id: string
  container_name: string
  exists: boolean
  running: boolean
  status: string
  image: string
  started_at: string
  finished_at: string
  restart_count: number
  env: Record<string, string>
  ports: ContainerPort[]
  resources?: ContainerResourceUsage | null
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

export async function fetchProjects(): Promise<Project[]> {
  const { data } = await http.get<{ items: Project[] }>('/api/projects')
  return data?.items ?? []
}

export async function createProject(payload: ProjectPayload): Promise<Project> {
  const { data } = await http.post<Project>('/api/projects', payload)
  return data
}

export async function updateProject(projectId: string, payload: ProjectPayload): Promise<Project> {
  const { data } = await http.put<Project>(`/api/projects/${encodeURIComponent(projectId)}`, payload)
  return data
}

export async function fetchProject(projectId: string): Promise<Project> {
  const { data } = await http.get<Project>(`/api/projects/${encodeURIComponent(projectId)}`)
  return data
}

export async function fetchProjectNetworks(projectId: string): Promise<ProjectNetwork[]> {
  const { data } = await http.get<{ items: ProjectNetwork[] }>(
    `/api/projects/${encodeURIComponent(projectId)}/networks`,
  )
  return data?.items ?? []
}

export async function createProjectNetwork(
  projectId: string,
  payload: ProjectNetworkPayload,
): Promise<ProjectNetwork> {
  const { data } = await http.post<ProjectNetwork>(
    `/api/projects/${encodeURIComponent(projectId)}/networks`,
    payload,
  )
  return data
}

export async function updateProjectNetwork(
  projectId: string,
  networkId: string,
  payload: ProjectNetworkPayload,
): Promise<ProjectNetwork> {
  const { data } = await http.put<ProjectNetwork>(
    `/api/projects/${encodeURIComponent(projectId)}/networks/${encodeURIComponent(networkId)}`,
    payload,
  )
  return data
}

export async function deleteProjectNetwork(projectId: string, networkId: string): Promise<void> {
  await http.delete(
    `/api/projects/${encodeURIComponent(projectId)}/networks/${encodeURIComponent(networkId)}`,
  )
}

export async function fetchServices(projectId: string): Promise<DockerService[]> {
  const { data } = await http.get<{ items: DockerService[] }>(
    `/api/projects/${encodeURIComponent(projectId)}/services`,
  )
  return data?.items ?? []
}

export async function createService(
  projectId: string,
  payload: ServicePayload,
): Promise<DockerService> {
  const { data } = await http.post<DockerService>(
    `/api/projects/${encodeURIComponent(projectId)}/services`,
    payload,
  )
  return data
}

export async function parseComposeServiceConfig(
  projectId: string,
  content: string,
): Promise<ParsedComposeServiceConfig> {
  const { data } = await http.post<ParsedComposeServiceConfig>(
    `/api/projects/${encodeURIComponent(projectId)}/services/compose/parse`,
    { content },
  )
  return data
}

export async function updateService(
  projectId: string,
  serviceId: string,
  payload: ServicePayload,
): Promise<DockerService> {
  const { data } = await http.put<DockerService>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}`,
    payload,
  )
  return data
}

export async function fetchService(projectId: string, serviceId: string): Promise<DockerService> {
  const { data } = await http.get<DockerService>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}`,
  )
  return data
}

export async function fetchContainerStatus(
  projectId: string,
  serviceId: string,
): Promise<ContainerStatus> {
  const { data } = await http.get<ContainerStatus>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container`,
  )
  return data
}

export async function fetchContainerResourceHistory(
  projectId: string,
  serviceId: string,
): Promise<ContainerResourceHistory> {
  const { data } = await http.get<ContainerResourceHistory>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/resources/history`,
  )
  return data
}

export async function fetchContainerLogs(
  projectId: string,
  serviceId: string,
): Promise<ContainerLogs> {
  const { data } = await http.get<ContainerLogs>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/logs`,
  )
  return data
}

export async function stopServiceContainer(
  projectId: string,
  serviceId: string,
): Promise<ContainerActionResponse> {
  const { data } = await http.post<ContainerActionResponse>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/stop`,
  )
  return data
}

export async function startServiceContainer(
  projectId: string,
  serviceId: string,
): Promise<ContainerActionResponse> {
  const { data } = await http.post<ContainerActionResponse>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/start`,
  )
  return data
}

export async function restartServiceContainer(
  projectId: string,
  serviceId: string,
): Promise<ContainerActionResponse> {
  const { data } = await http.post<ContainerActionResponse>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/restart`,
  )
  return data
}

export async function deleteServiceContainer(
  projectId: string,
  serviceId: string,
): Promise<ContainerActionResponse> {
  const { data } = await http.post<ContainerActionResponse>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/delete`,
  )
  return data
}

export async function createDeployment(
  projectId: string,
  serviceId: string,
  imageTag: string,
): Promise<CreatedTask> {
  const { data } = await http.post<CreatedTask>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/deployments`,
    { image_tag: imageTag },
  )
  return data
}

export async function fetchDeployments(projectId: string, serviceId: string): Promise<Deployment[]> {
  const { data } = await http.get<{ items: Deployment[] }>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/deployments`,
  )
  return data?.items ?? []
}

export async function fetchDeployment(deploymentId: string): Promise<Deployment> {
  const { data } = await http.get<Deployment>(`/api/deployments/${encodeURIComponent(deploymentId)}`)
  return data
}

export async function createImageBuild(
  projectId: string,
  serviceId: string,
  gitBranch: string,
  imageTag: string,
): Promise<CreatedTask> {
  const { data } = await http.post<CreatedTask>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/image-builds`,
    { git_branch: gitBranch, image_tag: imageTag },
  )
  return data
}

export async function fetchImageBuilds(
  projectId: string,
  serviceId: string,
  page = 1,
  pageSize = 10,
): Promise<ImageBuildsResponse> {
  const { data } = await http.get<ImageBuildsResponse>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/image-builds`,
    { params: { page, page_size: pageSize } },
  )
  return {
    items: data?.items ?? [],
    total: data?.total ?? 0,
    page: data?.page ?? page,
    page_size: data?.page_size ?? pageSize,
  }
}

export async function fetchImageBuild(buildId: string): Promise<ImageBuild> {
  const { data } = await http.get<ImageBuild>(`/api/image-builds/${encodeURIComponent(buildId)}`)
  return data
}

export async function fetchImageBuildBranches(
  projectId: string,
  serviceId: string,
): Promise<string[]> {
  const { data } = await http.get<{ items: string[] }>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/image-build-branches`,
  )
  return data?.items ?? []
}
