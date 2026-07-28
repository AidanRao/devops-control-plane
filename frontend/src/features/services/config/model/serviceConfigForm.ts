import type {
  BuildPlatform,
  BranchMatchOperator,
  BranchTracking,
  DockerService,
  ServiceCreatePayload,
  ServiceDefinitionPayload,
  ServiceEnvironment,
  ServiceEnvironmentPayload,
  ServiceEnvironmentVariable,
  ServicePortMapping,
} from '@/entities/service'

export type ServiceConfigSectionKey =
  | 'basic'
  | 'health'
  | 'environment-basic'
  | 'branch-tracking'
  | 'ports'
  | 'env'
  | 'volumes'
  | 'network'
  | 'build-enabled'
  | 'build-machine'
  | 'git-repository'
  | 'build-settings'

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

export interface ServiceDefinitionForm {
  name: string
  imageRepositoryId: string
  imageRepositoryName: string
  buildEnabled: boolean
  buildAgentId: string
  githubInstallationId: number
  githubRepositoryId: number
  githubRepositoryFullName: string
  dockerfilePath: string
  buildContextDir: string
  multiPlatformBuildEnabled: boolean
  buildPlatforms: BuildPlatform[]
  buildTimeoutMinutes: number
  networkIds: string[]
  networkNames: string[]
  networkDockerNames: string[]
  healthCheckEnabled: boolean
  healthCheckPort: number
  healthCheckPath: string
  healthCheckTimeoutSeconds: number
  healthCheckIntervalSeconds: number
  healthCheckRetries: number
}

export interface ServiceEnvironmentForm {
  agentId: string
  containerBaseName: string
  remark: string
  memoryLimitMb: number
  cpuLimit: number
  restartPolicy: string
  branchTrackingEnabled: boolean
  branchMatchOperator: BranchMatchOperator
  branchMatchValues: string[]
  ports: PortRow[]
  env: EnvRow[]
  volumes: VolumeRow[]
}

export type ServiceCreateForm = ServiceDefinitionForm & ServiceEnvironmentForm

export type ServiceConfigSource = (
  Partial<DockerService | ServiceEnvironment> & { branch_tracking?: BranchTracking }
) | null | undefined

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

export function createServiceDefinitionForm(): ServiceDefinitionForm {
  return {
    name: '',
    imageRepositoryId: '',
    imageRepositoryName: '',
    buildEnabled: false,
    buildAgentId: '',
    githubInstallationId: 0,
    githubRepositoryId: 0,
    githubRepositoryFullName: '',
    dockerfilePath: 'Dockerfile',
    buildContextDir: '.',
    multiPlatformBuildEnabled: false,
    buildPlatforms: [],
    buildTimeoutMinutes: 10,
    networkIds: [],
    networkNames: [],
    networkDockerNames: [],
    healthCheckEnabled: false,
    healthCheckPort: 0,
    healthCheckPath: '/',
    healthCheckTimeoutSeconds: 5,
    healthCheckIntervalSeconds: 2,
    healthCheckRetries: 5,
  }
}

export function createServiceEnvironmentForm(): ServiceEnvironmentForm {
  return {
    agentId: '',
    containerBaseName: '',
    remark: '',
    memoryLimitMb: 1024,
    cpuLimit: 2,
    restartPolicy: 'unless-stopped',
    branchTrackingEnabled: false,
    branchMatchOperator: 'is',
    branchMatchValues: [],
    ports: [],
    env: [],
    volumes: [],
  }
}

export function createServiceCreateForm(): ServiceCreateForm {
  return {
    ...createServiceDefinitionForm(),
    ...createServiceEnvironmentForm(),
  }
}

export function serviceConfigToForm(
  config: ServiceConfigSource,
  fallbackAgentId = '',
): ServiceCreateForm {
  const service = config && (
    'build' in config
    || 'health_check' in config
    || 'image_repository_id' in config
    || 'name' in config
  ) ? config as Partial<DockerService> : null
  const environment = config && (
    'agent_id' in config
    || 'container_base_name' in config
    || 'ports' in config
    || 'env' in config
    || 'volumes' in config
    || 'memory_limit_mb' in config
    || 'cpu_limit' in config
    || 'restart_policy' in config
    || 'branch_tracking' in config
  ) ? config as Partial<ServiceEnvironment> : null
  return {
    name: service?.name ?? '',
    agentId: environment?.agent_id || fallbackAgentId,
    containerBaseName: environment?.container_base_name ?? '',
    remark: environment?.remark ?? '',
    imageRepositoryId: service?.image_repository_id ?? '',
    imageRepositoryName:
      config && 'image_repository' in config ? config.image_repository ?? '' : '',
    buildEnabled: service?.build?.enabled ?? false,
    buildAgentId: service?.build?.agent_id || fallbackAgentId,
    githubInstallationId: service?.build?.github_installation_id ?? 0,
    githubRepositoryId: service?.build?.github_repository_id ?? 0,
    githubRepositoryFullName: service?.build?.github_repository_full_name ?? '',
    dockerfilePath: service?.build?.dockerfile_path ?? 'Dockerfile',
    buildContextDir: service?.build?.context_dir ?? '.',
    multiPlatformBuildEnabled: service?.build?.multi_platform_enabled ?? false,
    buildPlatforms: [...(service?.build?.platforms ?? [])],
    buildTimeoutMinutes: service?.build?.timeout_minutes ?? 10,
    networkIds: [...(config?.network_ids ?? [])],
    networkNames:
      config && 'networks' in config
        ? (config.networks ?? []).map((network) => network.name)
        : [],
    networkDockerNames:
      config && 'networks' in config
        ? (config.networks ?? []).map((network) => network.docker_name)
        : [],
    memoryLimitMb: environment?.memory_limit_mb ?? 1024,
    cpuLimit: environment?.cpu_limit ?? 2,
    restartPolicy: environment?.restart_policy ?? 'unless-stopped',
    branchTrackingEnabled:
      config && 'branch_tracking' in config ? config.branch_tracking?.enabled ?? false : false,
    branchMatchOperator:
      config && 'branch_tracking' in config ? config.branch_tracking?.operator ?? 'is' : 'is',
    branchMatchValues:
      config && 'branch_tracking' in config ? [...(config.branch_tracking?.branches ?? [])] : [],
    healthCheckEnabled: service?.health_check?.enabled ?? false,
    healthCheckPort: service?.health_check?.port ?? 0,
    healthCheckPath: service?.health_check?.path ?? '/',
    healthCheckTimeoutSeconds: service?.health_check?.timeout_seconds ?? 5,
    healthCheckIntervalSeconds: service?.health_check?.interval_seconds ?? 2,
    healthCheckRetries: service?.health_check?.retries ?? 5,
    ports: (environment?.ports ?? []).map(parsePort),
    env: (environment?.env ?? []).map((variable) => ({
      id: newId(),
      variableId: variable.id ?? null,
      key: variable.key,
      value: variable.value,
      sensitive: variable.sensitive,
      note: variable.note ?? '',
      createdAt: variable.created_at ?? null,
      updatedAt: variable.updated_at ?? null,
    })),
    volumes: (environment?.volumes ?? []).map(parseVolume),
  }
}

export function applyServiceCreateForm(
  target: ServiceCreateForm,
  config: ServiceConfigSource,
  fallbackAgentId = '',
) {
  Object.assign(target, serviceConfigToForm(config, fallbackAgentId))
}

function compactPorts(form: ServiceEnvironmentForm) {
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

function compactEnv(form: ServiceEnvironmentForm): ServiceEnvironmentVariable[] {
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

function compactVolumes(form: ServiceEnvironmentForm) {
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

export function serviceConfigFormToDefinitionPayload(form: ServiceDefinitionForm): ServiceDefinitionPayload {
  const payload: ServiceDefinitionPayload = {
    name: form.name.trim(),
    image_repository_id: form.imageRepositoryId.trim(),
    network_ids: [...new Set(form.networkIds.map((id) => id.trim()).filter(Boolean))],
    build: {
      enabled: form.buildEnabled,
      agent_id: form.buildAgentId.trim(),
      github_installation_id: Number(form.githubInstallationId) || 0,
      github_repository_id: Number(form.githubRepositoryId) || 0,
      github_repository_full_name: form.githubRepositoryFullName.trim(),
      dockerfile_path: form.dockerfilePath.trim() || 'Dockerfile',
      context_dir: form.buildContextDir.trim() || '.',
      multi_platform_enabled: form.multiPlatformBuildEnabled,
      platforms: form.multiPlatformBuildEnabled ? [...new Set(form.buildPlatforms)] : [],
      timeout_minutes: Number(form.buildTimeoutMinutes) || 10,
    },
    health_check: {
      enabled: form.healthCheckEnabled,
      port: form.healthCheckEnabled ? Number(form.healthCheckPort) || 0 : 0,
      path: form.healthCheckEnabled ? form.healthCheckPath.trim() || '/' : '/',
      timeout_seconds: Number(form.healthCheckTimeoutSeconds) || 5,
      interval_seconds: Number(form.healthCheckIntervalSeconds) || 0,
      retries: Number(form.healthCheckRetries) || 5,
    },
  }
  validateServiceDefinitionPayload(payload)
  return payload
}

export function serviceConfigFormToCreatePayload(form: ServiceCreateForm): ServiceCreatePayload {
  const productionBranch = form.branchMatchValues[0]?.trim() ?? ''
  if (form.buildEnabled && !productionBranch) {
    throw new Error('请选择 production 分支')
  }
  const production = serviceConfigFormToEnvironmentPayload({
    ...form,
    branchTrackingEnabled: false,
  })
  production.branch_tracking = form.buildEnabled
    ? { enabled: true, operator: 'is', branches: [productionBranch] }
    : { enabled: false, operator: 'is', branches: [] }
  return {
    service: serviceConfigFormToDefinitionPayload(form),
    production,
  }
}

export function serviceConfigFormToEnvironmentPayload(form: ServiceEnvironmentForm): ServiceEnvironmentPayload {
  const branches = [...new Set(form.branchMatchValues.map((branch) => branch.trim()).filter(Boolean))]
  if (form.branchTrackingEnabled) {
    if (['is', 'is_not'].includes(form.branchMatchOperator) && branches.length !== 1) {
      throw new Error('is 和 is not 必须且只能选择一个分支')
    }
    if (['in', 'not_in'].includes(form.branchMatchOperator) && !branches.length) {
      throw new Error('in 和 not in 至少需要选择一个分支')
    }
  }
  const payload: ServiceEnvironmentPayload = {
    agent_id: form.agentId.trim(),
    container_base_name: form.containerBaseName.trim(),
    remark: form.remark.trim() || null,
    ports: compactPorts(form),
    env: compactEnv(form),
    volumes: compactVolumes(form),
    memory_limit_mb: Number(form.memoryLimitMb),
    cpu_limit: Number(form.cpuLimit),
    restart_policy: form.restartPolicy.trim() || 'unless-stopped',
    branch_tracking: {
      enabled: form.branchTrackingEnabled,
      operator: form.branchMatchOperator,
      branches,
    },
  }

  if (!payload.agent_id || !payload.container_base_name) {
    throw new Error('Agent 和容器名不能为空')
  }
  if (!Number.isInteger(Number(payload.memory_limit_mb)) || Number(payload.memory_limit_mb) < 0) {
    throw new Error('最大内存不能小于 0')
  }
  if (Number(payload.cpu_limit) < 0) {
    throw new Error('最大 CPU 不能小于 0')
  }
  return payload
}

export function validateServiceDefinitionPayload(payload: ServiceDefinitionPayload) {
  if (!payload.name || !payload.image_repository_id) throw new Error('服务名称和镜像仓库不能为空')
  if (
    payload.build.enabled
    && (
      !payload.build.agent_id
      || !payload.build.github_installation_id
      || !payload.build.github_repository_id
      || !payload.build.github_repository_full_name
      || !payload.build.dockerfile_path
      || !payload.build.context_dir
    )
  ) {
    throw new Error('启用镜像构建时需要绑定 GitHub App installation 和仓库，并填写构建参数')
  }

  if (
    !Number.isInteger(Number(payload.build.timeout_minutes))
    || Number(payload.build.timeout_minutes) < 1
    || Number(payload.build.timeout_minutes) > 60
  ) {
    throw new Error('最长构建时间必须在 1 到 60 分钟之间')
  }

  if (payload.build.multi_platform_enabled) {
    if (!payload.build.platforms.length) throw new Error('请至少选择一个构建平台')
    if (
      payload.build.platforms.some(
        (platform) => !['linux/amd64', 'linux/arm64'].includes(platform),
      )
    ) {
      throw new Error('包含不支持的构建平台')
    }
  }

}
