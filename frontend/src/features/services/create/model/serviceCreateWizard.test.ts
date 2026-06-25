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

  it('renders live compose content from non-empty rows', () => {
    const form = createServiceConfigForm()
    Object.assign(form, {
      name: 'api',
      containerName: 'billing-api',
      imageRepositoryName: 'registry.example.com/billing/api',
      network: 'backend',
    })
    form.ports.push({ id: 1, host: '8080', container: '80' })

    const preview = buildComposePreview(form)
    expect(preview).toContain('"api":')
    expect(preview).toContain('registry.example.com/billing/api:latest')
    expect(preview).toContain('- "8080:80"')
  })

  it('quotes compose keys that may contain YAML punctuation', () => {
    const form = createServiceConfigForm()
    form.name = 'api:worker'
    form.network = 'team:backend'
    form.env.push({ id: 1, key: 'APP:MODE', value: 'prod' })

    const preview = buildComposePreview(form)

    expect(preview).toContain('"api:worker":')
    expect(preview).toContain('"APP:MODE": "prod"')
    expect(preview).toContain('"team:backend":')
  })
})
