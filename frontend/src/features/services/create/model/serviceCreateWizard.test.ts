import { describe, expect, it } from 'vitest'
import {
  createServiceCreateForm,
  serviceConfigFormToCreatePayload,
} from '@/features/services/config/model/serviceConfigForm'
import {
  buildComposePreview,
  firstInvalidStep,
  findComposeImageRepositoryCandidates,
  SERVICE_CREATE_STEPS,
  resolveBuildBranch,
  validateWizardStep,
} from './serviceCreateWizard'

function validForm() {
  const form = createServiceCreateForm()
  Object.assign(form, {
    name: 'api', containerBaseName: 'billing-api', agentId: 'agent-1',
    imageRepositoryId: 'repo-1', imageRepositoryName: 'registry.example.com/billing/api',
    buildEnabled: true, buildAgentId: 'agent-1', githubInstallationId: 10,
    githubRepositoryId: 20, githubRepositoryFullName: 'billing/api',
    branchTrackingEnabled: true, branchMatchOperator: 'is', branchMatchValues: ['main'],
  })
  return form
}

describe('service creation wizard', () => {
  it('keeps the five complete creation steps', () => {
    expect(SERVICE_CREATE_STEPS).toEqual(['基础信息', '镜像构建', '运行配置', '健康检查', '预览并创建'])
  })

  it('requires only the implicit production target on the basic step', () => {
    const form = createServiceCreateForm()
    expect(validateWizardStep(form, 0)).toBe('请填写服务名称')
    Object.assign(form, { name: 'api', containerBaseName: 'api', imageRepositoryId: 'repo-1' })
    expect(validateWizardStep(form, 0)).toBe('请选择 production 运行 Agent')
    form.agentId = 'agent-1'
    expect(validateWizardStep(form, 0)).toBe('')
  })

  it('serializes separate service and production payloads', () => {
    const form = validForm()
    Object.assign(form, { networkIds: ['network-1'], memoryLimitMb: 512, cpuLimit: 1.5 })
    expect(serviceConfigFormToCreatePayload(form)).toMatchObject({
      service: {
        name: 'api', image_repository_id: 'repo-1', network_ids: ['network-1'],
        build: { enabled: true, agent_id: 'agent-1', github_repository_full_name: 'billing/api' },
      },
      production: {
        agent_id: 'agent-1', container_base_name: 'billing-api', memory_limit_mb: 512, cpu_limit: 1.5,
      },
    })
  })

  it('includes production branch tracking in creation', () => {
    const form = validForm()
    expect(serviceConfigFormToCreatePayload(form).production.branch_tracking).toEqual({
      enabled: true, operator: 'is', branches: ['main'],
    })
  })

  it('always serializes the selected branch as the production is rule', () => {
    const form = validForm()
    Object.assign(form, {
      branchTrackingEnabled: false,
      branchMatchOperator: 'not_in',
      branchMatchValues: ['release', 'main'],
    })
    expect(serviceConfigFormToCreatePayload(form).production.branch_tracking).toEqual({
      enabled: true, operator: 'is', branches: ['release'],
    })
  })

  it('validates health checks and resource zero semantics', () => {
    const form = validForm()
    form.memoryLimitMb = 0
    form.cpuLimit = 0
    expect(validateWizardStep(form, 2)).toBe('')
    form.healthCheckEnabled = true
    expect(validateWizardStep(form, 3)).toBe('启用健康检查时请填写容器端口')
  })

  it('returns the earliest invalid step', () => {
    expect(firstInvalidStep(createServiceCreateForm())).toBe(0)
  })

  it('finds short compose image candidates', () => {
    const repositories = [
      { id: '1', name: 'api', full_name: 'registry.example.com/team/api' },
      { id: '2', name: 'api', full_name: 'mirror.example.com/team/api' },
    ] as any
    expect(findComposeImageRepositoryCandidates('api:latest', repositories)).toEqual(repositories)
  })

  it('resolves the preferred build branch', () => {
    expect(resolveBuildBranch(['main', 'release'], 'release')).toBe('release')
    expect(resolveBuildBranch(['main'], 'release')).toBe('main')
  })

  it('renders production compose preview', () => {
    const form = validForm()
    form.ports.push({ id: 1, mappingId: null, host: '8080', container: '80', createdAt: null, updatedAt: null })
    const preview = buildComposePreview(form)
    expect(preview).toContain('registry.example.com/billing/api:latest')
    expect(preview).toContain('- "8080:80"')
  })
})
