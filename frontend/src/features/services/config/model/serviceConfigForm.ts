import type {
  BuildPlatform,
  DockerService,
  ServiceEnvironmentPayload,
  ServicePayload,
} from '@/entities/service'

export interface PortRow {
  id: number
  host: string
  container: string
}

export interface EnvRow {
  id: number
  key: string
  value: string
}

export interface VolumeRow {
  id: number
  source: string
  target: string
  mode: string
}

export interface ServiceConfigForm {
  name: string
  defaultAgentId: string
  containerName: string
  imageRepositoryId: string
  imageRepositoryName: string
  buildEnabled: boolean
  buildAgentId: string
  gitRepository: string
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
  healthCheckPort: number
  healthCheckPath: string
  healthCheckTimeoutSeconds: number
  healthCheckIntervalSeconds: number
  healthCheckRetries: number
  enabledEnvironmentNames: string[]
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
  return { id: newId(), host: '', container: '' }
}

export function createEnvRow(): EnvRow {
  return { id: newId(), key: '', value: '' }
}

export function createVolumeRow(): VolumeRow {
  return { id: newId(), source: '', target: '', mode: '' }
}

export function parsePort(value: string): PortRow {
  const parts = value.split(':')
  const host = parts.length > 1 ? parts.slice(0, -1).join(':') : ''
  const container = parts.length > 1 ? parts[parts.length - 1] : parts[0] ?? ''
  return { id: newId(), host, container }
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
    gitRepository: '',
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
    healthCheckPort: 0,
    healthCheckPath: '/',
    healthCheckTimeoutSeconds: 5,
    healthCheckIntervalSeconds: 2,
    healthCheckRetries: 5,
    enabledEnvironmentNames: [],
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
    gitRepository: config?.git_repository ?? '',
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
    healthCheckPort: config?.health_check_port ?? 0,
    healthCheckPath: config?.health_check_path ?? '/',
    healthCheckTimeoutSeconds: config?.health_check_timeout_seconds ?? 5,
    healthCheckIntervalSeconds: config?.health_check_interval_seconds ?? 2,
    healthCheckRetries: config?.health_check_retries ?? 5,
    enabledEnvironmentNames:
      config && 'environments' in config
        ? config.environments?.filter((item) => item.enabled).map((item) => item.environment_name) ?? []
        : [],
    ports: (config?.ports ?? []).map(parsePort),
    env: Object.entries(config?.env ?? {}).map(([key, value]) => ({
      id: newId(),
      key,
      value,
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
  const ports: string[] = []
  for (const row of form.ports) {
    const host = row.host.trim()
    const container = row.container.trim()
    if (!host && !container) continue
    if (!host || !container) throw new Error('端口映射需要同时填写主机端口和容器端口')
    ports.push(`${host}:${container}`)
  }
  return ports
}

function compactEnv(form: ServiceConfigForm) {
  const env: Record<string, string> = {}
  for (const row of form.env) {
    const key = row.key.trim()
    if (!key && !row.value.trim()) continue
    if (!key) throw new Error('环境变量名称不能为空')
    env[key] = row.value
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

export function serviceConfigFormToPayload(form: ServiceConfigForm): ServicePayload {
  const payload: ServicePayload = {
    name: form.name.trim(),
    default_agent_id: form.defaultAgentId.trim(),
    container_name: form.containerName.trim(),
    image_repository_id: form.imageRepositoryId.trim(),
    build_enabled: form.buildEnabled,
    build_agent_id: form.buildEnabled ? form.buildAgentId.trim() : '',
    git_repository: form.buildEnabled ? form.gitRepository.trim() : '',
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
    health_check_port: Number(form.healthCheckPort) || 0,
    health_check_path: form.healthCheckPath.trim() || '/',
    health_check_timeout_seconds: Number(form.healthCheckTimeoutSeconds) || 5,
    health_check_interval_seconds: Number(form.healthCheckIntervalSeconds) || 2,
    health_check_retries: Number(form.healthCheckRetries) || 5,
    enabled_environment_names: [...new Set(form.enabledEnvironmentNames.map((name) => name.trim()).filter(Boolean))],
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

  if (
    payload.build_enabled
    && (
      !payload.build_agent_id
      || !payload.git_repository
      || !payload.default_git_branch
      || !payload.dockerfile_path
      || !payload.build_context_dir
    )
  ) {
    throw new Error('启用镜像构建时需要填写构建 Agent、Git 仓库、默认分支、Dockerfile 和工作目录')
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
