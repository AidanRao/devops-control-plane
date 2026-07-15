import type {
  BuildPlatform,
  DockerService,
  ServiceEnvironmentConfigPayload,
  ServiceEnvironmentPayload,
  ServiceEnvironmentVariable,
  ServicePortMapping,
  ServicePayload,
} from '@/entities/service'

export interface PortRow {
  id: number
  mappingId: string | null
  host: string
  container: string
  createdAt: string | null
  updatedAt: string | null
}

export interface EnvRow {
  id: number
  variableId: string | null
  key: string
  value: string
  sensitive: boolean
  note: string
  createdAt: string | null
  updatedAt: string | null
}

export type EnvRowInput = Pick<EnvRow, 'key' | 'value' | 'sensitive' | 'note'>
  & Partial<Pick<EnvRow, 'variableId' | 'createdAt' | 'updatedAt'>>

export interface VolumeRow {
  id: number
  source: string
  target: string
  mode: string
}

export interface EnvironmentConfigRow {
  environmentName: string
  enabled: boolean
  agentId: string
}

export interface ServiceConfigForm {
  name: string
  defaultAgentId: string
  containerName: string
  imageRepositoryId: string
  imageRepositoryName: string
  buildEnabled: boolean
  buildAgentId: string
  githubInstallationId: number
  githubRepositoryId: number
  githubRepositoryFullName: string
  defaultGitBranch: string
  dockerfilePath: string
  buildContextDir: string
  multiPlatformBuildEnabled: boolean
  buildPlatforms: BuildPlatform[]
  buildTimeoutMinutes: number
  networkIds: string[]
  networkNames: string[]
  networkDockerNames: string[]
  memoryLimitMb: number
  cpuLimit: number
  restartPolicy: string
  healthCheckEnabled: boolean
  healthCheckPort: number
  healthCheckPath: string
  healthCheckTimeoutSeconds: number
  healthCheckIntervalSeconds: number
  healthCheckRetries: number
  environmentConfigs: EnvironmentConfigRow[]
  ports: PortRow[]
  env: EnvRow[]
  volumes: VolumeRow[]
}

export type ServiceConfigSource = Partial<ServicePayload | DockerService> | null | undefined

let nextRowId = 1

function newId() {
  const id = nextRowId
  nextRowId += 1
  return id
}

export function createPortRow(): PortRow {
  return {
    id: newId(),
    mappingId: null,
    host: '',
    container: '',
    createdAt: null,
    updatedAt: null,
  }
}

export function createEnvRow(): EnvRow {
  return {
    id: newId(),
    variableId: null,
    key: '',
    value: '',
    sensitive: false,
    note: '',
    createdAt: null,
    updatedAt: null,
  }
}

export function createVolumeRow(): VolumeRow {
  return { id: newId(), source: '', target: '', mode: '' }
}

export function parsePort(mapping: ServicePortMapping): PortRow {
  return {
    id: newId(),
    mappingId: mapping.id ?? null,
    host: String(mapping.host_port),
    container: String(mapping.container_port),
    createdAt: mapping.created_at ?? null,
    updatedAt: mapping.updated_at ?? null,
  }
}

export function parseVolume(value: string): VolumeRow {
  const [source = '', target = '', ...modeParts] = value.split(':')
  return { id: newId(), source, target, mode: modeParts.join(':') }
}

export function createServiceConfigForm(): ServiceConfigForm {
  return {
    name: '',
    defaultAgentId: '',
    containerName: '',
    imageRepositoryId: '',
    imageRepositoryName: '',
    buildEnabled: false,
    buildAgentId: '',
    githubInstallationId: 0,
    githubRepositoryId: 0,
    githubRepositoryFullName: '',
    defaultGitBranch: 'main',
    dockerfilePath: 'Dockerfile',
    buildContextDir: '.',
    multiPlatformBuildEnabled: false,
    buildPlatforms: [],
    buildTimeoutMinutes: 10,
    networkIds: [],
    networkNames: [],
    networkDockerNames: [],
    memoryLimitMb: 1024,
    cpuLimit: 2,
    restartPolicy: 'unless-stopped',
    healthCheckEnabled: false,
    healthCheckPort: 0,
    healthCheckPath: '/',
    healthCheckTimeoutSeconds: 5,
    healthCheckIntervalSeconds: 2,
    healthCheckRetries: 5,
    environmentConfigs: [],
    ports: [],
    env: [],
    volumes: [],
  }
}

export function serviceConfigToForm(
  config: ServiceConfigSource,
  fallbackAgentId = '',
): ServiceConfigForm {
  return {
    name: config?.name ?? '',
    defaultAgentId: config?.default_agent_id || fallbackAgentId,
    containerName: config?.container_name ?? '',
    imageRepositoryId: config?.image_repository_id ?? '',
    imageRepositoryName:
      config && 'image_repository' in config ? config.image_repository ?? '' : '',
    buildEnabled: config?.build_enabled ?? false,
    buildAgentId: config?.build_agent_id || fallbackAgentId,
    githubInstallationId: config?.github_installation_id ?? 0,
    githubRepositoryId: config?.github_repository_id ?? 0,
    githubRepositoryFullName: config?.github_repository_full_name ?? '',
    defaultGitBranch: config?.default_git_branch ?? 'main',
    dockerfilePath: config?.dockerfile_path ?? 'Dockerfile',
    buildContextDir: config?.build_context_dir ?? '.',
    multiPlatformBuildEnabled: config?.multi_platform_build_enabled ?? false,
    buildPlatforms: [...(config?.build_platforms ?? [])],
    buildTimeoutMinutes: config?.build_timeout_minutes ?? 10,
    networkIds: [...(config?.network_ids ?? [])],
    networkNames:
      config && 'networks' in config
        ? (config.networks ?? []).map((network) => network.name)
        : [],
    networkDockerNames:
      config && 'networks' in config
        ? (config.networks ?? []).map((network) => network.docker_name)
        : [],
    memoryLimitMb: config?.memory_limit_mb ?? 1024,
    cpuLimit: config?.cpu_limit ?? 2,
    restartPolicy: config?.restart_policy ?? 'unless-stopped',
    healthCheckEnabled: Boolean(config?.health_check_port),
    healthCheckPort: config?.health_check_port ?? 0,
    healthCheckPath: config?.health_check_path ?? '/',
    healthCheckTimeoutSeconds: config?.health_check_timeout_seconds ?? 5,
    healthCheckIntervalSeconds: config?.health_check_interval_seconds ?? 2,
    healthCheckRetries: config?.health_check_retries ?? 5,
    environmentConfigs:
      config && 'environments' in config
        ? config.environments?.map((item) => ({
            environmentName: item.environment_name,
            enabled: item.enabled,
            agentId: item.agent_id,
          })) ?? []
        : [],
    ports: (config?.ports ?? []).map(parsePort),
    env: (config?.env ?? []).map((variable) => ({
      id: newId(),
      variableId: variable.id ?? null,
      key: variable.key,
      value: variable.value,
      sensitive: variable.sensitive,
      note: variable.note ?? '',
      createdAt: variable.created_at ?? null,
      updatedAt: variable.updated_at ?? null,
    })),
    volumes: (config?.volumes ?? []).map(parseVolume),
  }
}

export function applyServiceConfigForm(
  target: ServiceConfigForm,
  config: ServiceConfigSource,
  fallbackAgentId = '',
) {
  Object.assign(target, serviceConfigToForm(config, fallbackAgentId))
}

function compactPorts(form: ServiceConfigForm) {
  const ports: ServicePortMapping[] = []
  const endpoints = new Set<string>()
  for (const row of form.ports) {
    const host = row.host.trim()
    const container = row.container.trim()
    if (!host && !container) continue
    if (!host || !container) throw new Error('端口映射需要同时填写主机端口和容器端口')
    const hostPort = Number(host)
    const containerPort = Number(container)
    if (!Number.isInteger(hostPort) || hostPort < 1 || hostPort > 65535) {
      throw new Error('主机端口必须是 1 到 65535 之间的整数')
    }
    if (!Number.isInteger(containerPort) || containerPort < 1 || containerPort > 65535) {
      throw new Error('容器端口必须是 1 到 65535 之间的整数')
    }
    const endpoint = `${hostPort}:${containerPort}`
    if (endpoints.has(endpoint)) throw new Error(`端口映射不能重复：${endpoint}`)
    ports.push({
      id: row.mappingId,
      host_port: hostPort,
      container_port: containerPort,
      created_at: row.createdAt,
      updated_at: row.updatedAt,
    })
    endpoints.add(endpoint)
  }
  return ports
}

function compactEnv(form: ServiceConfigForm): ServiceEnvironmentVariable[] {
  const env: ServiceEnvironmentVariable[] = []
  const keys = new Set<string>()
  for (const row of form.env) {
    const key = row.key.trim()
    if (!key && !row.value.trim() && !row.note.trim()) continue
    if (!key) throw new Error('环境变量名称不能为空')
    if (keys.has(key)) throw new Error(`环境变量名称不能重复：${key}`)
    env.push({
      id: row.variableId,
      key,
      value: row.value,
      sensitive: row.sensitive,
      note: row.note.trim() || null,
      created_at: row.createdAt,
      updated_at: row.updatedAt,
    })
    keys.add(key)
  }
  return env
}

function compactVolumes(form: ServiceConfigForm) {
  const volumes: string[] = []
  for (const row of form.volumes) {
    const source = row.source.trim()
    const target = row.target.trim()
    const mode = row.mode.trim()
    if (!source && !target) continue
    if (!source || !target) throw new Error('卷挂载需要同时填写来源路径和容器路径')
    volumes.push(mode ? `${source}:${target}:${mode}` : `${source}:${target}`)
  }
  return volumes
}

function compactEnvironmentConfigs(form: ServiceConfigForm): ServiceEnvironmentConfigPayload[] {
  return form.environmentConfigs.map((row) => ({
    environment_name: row.environmentName.trim(),
    enabled: row.enabled,
    agent_id: row.enabled ? row.agentId.trim() : '',
  })).filter((row) => row.environment_name)
}

function resolveDefaultAgentId(form: ServiceConfigForm, environmentConfigs: ServiceEnvironmentConfigPayload[]) {
  const configuredDefault = form.defaultAgentId.trim()
  if (configuredDefault) return configuredDefault
  return environmentConfigs.find((row) => row.enabled && row.agent_id)?.agent_id ?? ''
}

export function serviceConfigFormToPayload(form: ServiceConfigForm): ServicePayload {
  const environmentConfigs = compactEnvironmentConfigs(form)
  const payload: ServicePayload = {
    name: form.name.trim(),
    default_agent_id: resolveDefaultAgentId(form, environmentConfigs),
    container_name: form.containerName.trim(),
    image_repository_id: form.imageRepositoryId.trim(),
    build_enabled: form.buildEnabled,
    build_agent_id: form.buildEnabled ? form.buildAgentId.trim() : '',
    github_installation_id: form.buildEnabled ? Number(form.githubInstallationId) || 0 : 0,
    github_repository_id: form.buildEnabled ? Number(form.githubRepositoryId) || 0 : 0,
    github_repository_full_name: form.buildEnabled ? form.githubRepositoryFullName.trim() : '',
    default_git_branch: form.buildEnabled ? form.defaultGitBranch.trim() || 'main' : 'main',
    dockerfile_path: form.buildEnabled ? form.dockerfilePath.trim() || 'Dockerfile' : 'Dockerfile',
    build_context_dir: form.buildEnabled ? form.buildContextDir.trim() || '.' : '.',
    multi_platform_build_enabled: form.buildEnabled && form.multiPlatformBuildEnabled,
    build_platforms:
      form.buildEnabled && form.multiPlatformBuildEnabled
        ? [...new Set(form.buildPlatforms)]
        : [],
    build_timeout_minutes: Number(form.buildTimeoutMinutes) || 10,
    ports: compactPorts(form),
    env: compactEnv(form),
    volumes: compactVolumes(form),
    network_ids: [...new Set(form.networkIds.map((id) => id.trim()).filter(Boolean))],
    memory_limit_mb: Number(form.memoryLimitMb),
    cpu_limit: Number(form.cpuLimit),
    restart_policy: form.restartPolicy.trim() || 'unless-stopped',
    health_check_port: form.healthCheckEnabled ? Number(form.healthCheckPort) || 0 : 0,
    health_check_path: form.healthCheckEnabled ? form.healthCheckPath.trim() || '/' : '/',
    health_check_timeout_seconds: Number(form.healthCheckTimeoutSeconds) || 5,
    health_check_interval_seconds: Number(form.healthCheckIntervalSeconds) || 2,
    health_check_retries: Number(form.healthCheckRetries) || 5,
    environment_configs: environmentConfigs,
  }

  validateServicePayload(payload)
  return payload
}

export function serviceConfigFormToEnvironmentPayload(form: ServiceConfigForm): ServiceEnvironmentPayload {
  const payload: ServiceEnvironmentPayload = {
    agent_id: form.defaultAgentId.trim(),
    container_base_name: form.containerName.trim(),
    ports: compactPorts(form),
    env: compactEnv(form),
    volumes: compactVolumes(form),
    network_ids: [...new Set(form.networkIds.map((id) => id.trim()).filter(Boolean))],
    memory_limit_mb: Number(form.memoryLimitMb),
    cpu_limit: Number(form.cpuLimit),
    restart_policy: form.restartPolicy.trim() || 'unless-stopped',
  }

  if (!payload.agent_id || !payload.container_base_name) {
    throw new Error('Agent 和容器名不能为空')
  }
  if (!Number.isInteger(Number(payload.memory_limit_mb)) || Number(payload.memory_limit_mb) < 1) {
    throw new Error('最大内存必须为正整数')
  }
  if (Number(payload.cpu_limit) <= 0) {
    throw new Error('最大 CPU 必须大于 0')
  }
  return payload
}

export function validateServicePayload(payload: ServicePayload) {
  if (!payload.name || !payload.default_agent_id || !payload.container_name || !payload.image_repository_id) {
    throw new Error('服务名称、Agent、容器名和镜像仓库不能为空')
  }
  if (!payload.environment_configs.some((environment) => environment.enabled)) {
    throw new Error('请至少启用一个服务环境')
  }
  for (const environment of payload.environment_configs) {
    if (environment.enabled && !environment.agent_id.trim()) {
      throw new Error(`请为 ${environment.environment_name} 环境选择运行 Agent`)
    }
  }

  if (
    payload.build_enabled
    && (
      !payload.build_agent_id
      || !payload.github_installation_id
      || !payload.github_repository_id
      || !payload.github_repository_full_name
      || !payload.default_git_branch
      || !payload.dockerfile_path
      || !payload.build_context_dir
    )
  ) {
    throw new Error('启用镜像构建时需要绑定 GitHub App installation 和仓库，并填写构建参数')
  }

  if (
    !Number.isInteger(Number(payload.build_timeout_minutes))
    || Number(payload.build_timeout_minutes) < 1
    || Number(payload.build_timeout_minutes) > 60
  ) {
    throw new Error('最长构建时间必须在 1 到 60 分钟之间')
  }

  if (payload.multi_platform_build_enabled) {
    if (!payload.build_platforms.length) throw new Error('请至少选择一个构建平台')
    if (
      payload.build_platforms.some(
        (platform) => !['linux/amd64', 'linux/arm64'].includes(platform),
      )
    ) {
      throw new Error('包含不支持的构建平台')
    }
  }

  if (!Number.isInteger(Number(payload.memory_limit_mb)) || Number(payload.memory_limit_mb) < 1) {
    throw new Error('最大内存必须为正整数')
  }
  if (Number(payload.cpu_limit) <= 0) {
    throw new Error('最大 CPU 必须大于 0')
  }
}
