import { describe, expect, it } from 'vitest'
import {
  createServiceConfigForm,
  serviceConfigFormToPayload,
  serviceConfigToForm,
} from '@/features/services/config/model/serviceConfigForm'
import {
  buildComposePreview,
  firstInvalidStep,
  findComposeImageRepositoryCandidates,
  SERVICE_CREATE_STEPS,
  resolveBuildBranch,
  validateWizardStep,
} from './serviceCreateWizard'

function createValidBuildForm() {
  const form = createServiceConfigForm()
  Object.assign(form, {
    name: 'api',
    containerName: 'billing-api',
    defaultAgentId: 'agent-1',
    imageRepositoryId: 'repo-1',
    buildEnabled: true,
    buildAgentId: 'agent-1',
    githubInstallationId: 10,
    githubRepositoryId: 20,
    githubRepositoryFullName: 'billing/api',
    defaultGitBranch: 'main',
    dockerfilePath: 'Dockerfile',
    buildContextDir: '.',
    environmentConfigs: [
      { environmentName: 'production', enabled: true, agentId: 'agent-1' },
    ],
  })
  return form
}

describe('service creation wizard', () => {
  it('places health check after runtime and before review', () => {
    expect(SERVICE_CREATE_STEPS).toEqual(['基础信息', '镜像构建', '运行配置', '健康检查', '预览并创建'])
  })

  it('uses persisted build defaults in the payload', () => {
    const form = createServiceConfigForm()
    Object.assign(form, {
      name: 'api',
      containerName: 'billing-api',
      defaultAgentId: 'agent-1',
      imageRepositoryId: 'repo-1',
      buildEnabled: true,
      buildAgentId: 'agent-1',
      githubInstallationId: 10,
      githubRepositoryId: 20,
      githubRepositoryFullName: 'billing/api',
      defaultGitBranch: 'release/2026.06',
      dockerfilePath: 'docker/api.Dockerfile',
      environmentConfigs: [
        { environmentName: 'dev', enabled: true, agentId: 'agent-1' },
      ],
    })

    expect(serviceConfigFormToPayload(form)).toMatchObject({
      default_git_branch: 'release/2026.06',
      dockerfile_path: 'docker/api.Dockerfile',
    })
  })

  it('validates each step independently', () => {
    const form = createServiceConfigForm()

    expect(validateWizardStep(form, 0)).toBe('请填写服务名称')
    form.name = 'api'
    form.containerName = 'billing-api'
    form.imageRepositoryId = 'repo-1'
    form.environmentConfigs = [
      { environmentName: 'dev', enabled: true, agentId: 'agent-1' },
    ]

    expect(validateWizardStep(form, 0)).toBe('')
  })

  it('validates health check only when enabled', () => {
    const form = createValidBuildForm()
    form.healthCheckEnabled = false
    form.healthCheckPort = 0

    expect(validateWizardStep(form, 3)).toBe('')

    form.healthCheckEnabled = true
    expect(validateWizardStep(form, 3)).toBe('启用健康检查时请填写容器端口')

    form.healthCheckPort = 80
    form.healthCheckPath = 'health'
    expect(validateWizardStep(form, 3)).toBe('健康检查路径必须以 / 开头')

    form.healthCheckPath = '/health'
    expect(validateWizardStep(form, 3)).toBe('')
  })

  it('serializes disabled health checks as port 0', () => {
    const form = createValidBuildForm()
    form.healthCheckEnabled = false
    form.healthCheckPort = 8080
    form.healthCheckPath = '/ready'

    expect(serviceConfigFormToPayload(form)).toMatchObject({
      health_check_port: 0,
      health_check_path: '/',
    })
  })

  it('requires an agent for each enabled environment', () => {
    const form = createServiceConfigForm()
    Object.assign(form, {
      name: 'api',
      containerName: 'billing-api',
      imageRepositoryId: 'repo-1',
      environmentConfigs: [
        { environmentName: 'dev', enabled: true, agentId: '' },
        { environmentName: 'prod', enabled: false, agentId: '' },
      ],
    })

    expect(validateWizardStep(form, 0)).toBe('请为 dev 环境选择运行 Agent')
    form.environmentConfigs[0].agentId = 'agent-1'
    expect(validateWizardStep(form, 0)).toBe('')
  })

  it('requires at least one enabled environment', () => {
    const form = createServiceConfigForm()
    Object.assign(form, {
      name: 'api',
      containerName: 'billing-api',
      imageRepositoryId: 'repo-1',
      environmentConfigs: [
        { environmentName: 'dev', enabled: false, agentId: '' },
        { environmentName: 'prod', enabled: false, agentId: '' },
      ],
    })

    expect(validateWizardStep(form, 0)).toBe('请至少启用一个服务环境')
  })

  it('returns the earliest invalid step', () => {
    const form = createServiceConfigForm()

    expect(firstInvalidStep(form)).toBe(0)
  })

  it('finds repository candidates for short compose image names', () => {
    const repositories = [
      { id: 'repo-1', name: 'api', full_name: 'registry.example.com/team/api' },
      { id: 'repo-2', name: 'test-case-generate', full_name: 'registry.example.com/team/test-case-generate' },
      { id: 'repo-3', name: 'test-case-generate', full_name: 'mirror.example.com/team/test-case-generate' },
    ] as any

    expect(findComposeImageRepositoryCandidates('test-case-generate:latest', repositories)).toEqual([
      repositories[1],
      repositories[2],
    ])
    expect(findComposeImageRepositoryCandidates('registry.example.com/team/test-case-generate:latest', repositories)).toEqual([])
  })

  it('prefers the configured build branch when available', () => {
    expect(resolveBuildBranch(['main', 'release'], 'release')).toBe('release')
    expect(resolveBuildBranch([{ name: 'main', commit_sha: 'abc123', short_commit: 'abc123' }], 'main')).toBe('main')
    expect(resolveBuildBranch(['main'], 'release')).toBe('main')
    expect(resolveBuildBranch([], 'release')).toBe('')
    expect(resolveBuildBranch(['release', 'main'], 'main')).toBe('main')
    expect(resolveBuildBranch(['release'], 'main')).toBe('release')
  })

  it('uses build defaults when importing an older compose payload', () => {
    const form = serviceConfigToForm({
      name: 'api',
      default_agent_id: '',
      container_name: 'billing-api',
      image_repository_id: 'repo-1',
    })

    expect(form.defaultGitBranch).toBe('main')
    expect(form.dockerfilePath).toBe('Dockerfile')
  })

  it('uses the new build-setting defaults', () => {
    const form = createServiceConfigForm()
    expect(form.multiPlatformBuildEnabled).toBe(false)
    expect(form.buildPlatforms).toEqual([])
    expect(form.buildTimeoutMinutes).toBe(10)
  })

  it('serializes enabled multi-platform settings', () => {
    const form = createValidBuildForm()
    form.multiPlatformBuildEnabled = true
    form.buildPlatforms = ['linux/amd64', 'linux/arm64']
    form.buildTimeoutMinutes = 60

    expect(serviceConfigFormToPayload(form)).toMatchObject({
      multi_platform_build_enabled: true,
      build_platforms: ['linux/amd64', 'linux/arm64'],
      build_timeout_minutes: 60,
    })
  })

  it('serializes the GitHub App repository binding', () => {
    const form = createValidBuildForm()

    expect(serviceConfigFormToPayload(form)).toMatchObject({
      github_installation_id: 10,
      github_repository_id: 20,
      github_repository_full_name: 'billing/api',
    })

    form.buildEnabled = false
    expect(serviceConfigFormToPayload(form)).toMatchObject({
      github_installation_id: 0,
      github_repository_id: 0,
      github_repository_full_name: '',
    })
  })

  it('serializes selected project network ids and resource limits', () => {
    const form = createServiceConfigForm()
    Object.assign(form, {
      name: 'gateway',
      containerName: 'gateway',
      defaultAgentId: 'agent-1',
      imageRepositoryId: 'repo-1',
      networkIds: ['network-1', 'network-2'],
      memoryLimitMb: 512,
      cpuLimit: 1.5,
      environmentConfigs: [
        { environmentName: 'dev', enabled: true, agentId: 'agent-1' },
      ],
    })

    expect(serviceConfigFormToPayload(form)).toMatchObject({
      network_ids: ['network-1', 'network-2'],
      memory_limit_mb: 512,
      cpu_limit: 1.5,
    })
  })

  it('serializes per-environment agent selections', () => {
    const form = createValidBuildForm()
    form.defaultAgentId = ''
    form.environmentConfigs = [
      { environmentName: 'production', enabled: true, agentId: 'agent-1' },
      { environmentName: 'prod', enabled: true, agentId: 'agent-2' },
      { environmentName: 'stage', enabled: false, agentId: '' },
    ]

    expect(serviceConfigFormToPayload(form)).toMatchObject({
      default_agent_id: 'agent-1',
      environment_configs: [
        { environment_name: 'production', enabled: true, agent_id: 'agent-1' },
        { environment_name: 'prod', enabled: true, agent_id: 'agent-2' },
        { environment_name: 'stage', enabled: false, agent_id: '' },
      ],
    })
  })

  it('renders selected networks in compose preview', () => {
    const form = createServiceConfigForm()
    Object.assign(form, {
      name: 'gateway',
      imageRepositoryName: 'registry.example.com/joinup/gateway',
      networkIds: ['network-1', 'network-2'],
      networkDockerNames: ['joinup-public', 'joinup-private'],
    })

    const preview = buildComposePreview(form)

    expect(preview).toContain('networks:')
    expect(preview).toContain('"joinup-public":')
    expect(preview).toContain('"joinup-private":')
  })

  it.each([0, 61])('rejects build timeout %s', (minutes) => {
    const form = createValidBuildForm()
    form.buildTimeoutMinutes = minutes
    expect(validateWizardStep(form, 1)).toBe('最长构建时间必须在 1 到 60 分钟之间')
  })

  it('requires a supported platform when multi-platform build is enabled', () => {
    const form = createValidBuildForm()
    form.multiPlatformBuildEnabled = true
    expect(validateWizardStep(form, 1)).toBe('请至少选择一个构建平台')
    form.buildPlatforms = ['linux/riscv64' as never]
    expect(validateWizardStep(form, 1)).toBe('包含不支持的构建平台')
  })

  it('renders live compose content from non-empty rows', () => {
    const form = createServiceConfigForm()
    Object.assign(form, {
      name: 'api',
      containerName: 'billing-api',
      imageRepositoryName: 'registry.example.com/billing/api',
      networkIds: ['network-1'],
      networkDockerNames: ['backend'],
      memoryLimitMb: 256,
      cpuLimit: 0.5,
    })
    form.ports.push({
      id: 1,
      mappingId: null,
      host: '8080',
      container: '80',
      createdAt: null,
      updatedAt: null,
    })

    const preview = buildComposePreview(form)
    expect(preview).toContain('"api":')
    expect(preview).toContain('registry.example.com/billing/api:latest')
    expect(preview).toContain('- "8080:80"')
    expect(preview).toContain('mem_limit: "256m"')
    expect(preview).toContain('cpus: "0.5"')
  })

  it('quotes compose keys that may contain YAML punctuation', () => {
    const form = createServiceConfigForm()
    form.name = 'api:worker'
    form.networkIds = ['network-1']
    form.networkDockerNames = ['team:backend']
    form.env.push({
      id: 1,
      variableId: null,
      key: 'APP:MODE',
      value: 'prod',
      sensitive: false,
      note: '',
      createdAt: null,
      updatedAt: null,
    })

    const preview = buildComposePreview(form)

    expect(preview).toContain('"api:worker":')
    expect(preview).toContain('"APP:MODE": "prod"')
    expect(preview).toContain('"team:backend":')
  })
})
