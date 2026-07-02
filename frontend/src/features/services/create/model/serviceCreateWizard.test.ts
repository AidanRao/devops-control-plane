import { describe, expect, it } from 'vitest'
import {
  createServiceConfigForm,
  serviceConfigFormToPayload,
  serviceConfigToForm,
} from '@/features/services/config/model/serviceConfigForm'
import {
  buildComposePreview,
  firstInvalidStep,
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
    gitRepository: 'git@example.com:billing/api.git',
    defaultGitBranch: 'main',
    dockerfilePath: 'Dockerfile',
    buildContextDir: '.',
  })
  return form
}

describe('service creation wizard', () => {
  it('uses persisted build defaults in the payload', () => {
    const form = createServiceConfigForm()
    Object.assign(form, {
      name: 'api',
      containerName: 'billing-api',
      defaultAgentId: 'agent-1',
      imageRepositoryId: 'repo-1',
      buildEnabled: true,
      buildAgentId: 'agent-1',
      gitRepository: 'git@example.com:billing/api.git',
      defaultGitBranch: 'release/2026.06',
      dockerfilePath: 'docker/api.Dockerfile',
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
    form.defaultAgentId = 'agent-1'
    form.imageRepositoryId = 'repo-1'

    expect(validateWizardStep(form, 0)).toBe('')
  })

  it('returns the earliest invalid step', () => {
    const form = createServiceConfigForm()

    expect(firstInvalidStep(form)).toBe(0)
  })

  it('prefers the configured build branch when available', () => {
    expect(resolveBuildBranch(['main', 'release'], 'release')).toBe('release')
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
    })

    expect(serviceConfigFormToPayload(form)).toMatchObject({
      network_ids: ['network-1', 'network-2'],
      memory_limit_mb: 512,
      cpu_limit: 1.5,
    })
  })

  it('serializes enabled project environments', () => {
    const form = createValidBuildForm()
    form.enabledEnvironmentNames = ['dev', 'prod']

    expect(serviceConfigFormToPayload(form)).toMatchObject({
      enabled_environment_names: ['dev', 'prod'],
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
    form.ports.push({ id: 1, host: '8080', container: '80' })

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
    form.env.push({ id: 1, key: 'APP:MODE', value: 'prod' })

    const preview = buildComposePreview(form)

    expect(preview).toContain('"api:worker":')
    expect(preview).toContain('"APP:MODE": "prod"')
    expect(preview).toContain('"team:backend":')
  })
})
