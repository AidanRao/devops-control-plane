import { describe, expect, it } from 'vitest'
import {
  createServiceCreateForm,
  serviceConfigFormToEnvironmentPayload,
  serviceConfigFormToDefinitionPayload,
  serviceConfigToForm,
} from './serviceConfigForm'

describe('structured service environment variables', () => {
  it('keeps sensitive and note metadata when loading and saving', () => {
    const form = serviceConfigToForm({
      env: [{
        key: 'API_TOKEN',
        value: 'secret',
        sensitive: true,
        note: '每季度轮换',
      }],
    })
    form.agentId = 'agent-1'
    form.containerBaseName = 'api'

    expect(form.env[0]).toMatchObject({
      key: 'API_TOKEN',
      value: 'secret',
      sensitive: true,
      note: '每季度轮换',
    })
    expect(serviceConfigFormToEnvironmentPayload(form).env).toEqual([{
      id: null,
      key: 'API_TOKEN',
      value: 'secret',
      sensitive: true,
      note: '每季度轮换',
      created_at: null,
      updated_at: null,
    }])
    expect(serviceConfigFormToEnvironmentPayload(form)).not.toHaveProperty('network_ids')
  })

  it('defaults new variables to non-sensitive and rejects duplicate keys', () => {
    const form = createServiceCreateForm()
    form.agentId = 'agent-1'
    form.containerBaseName = 'api'
    form.env = [
      { id: 1, variableId: null, key: 'APP_ENV', value: 'prod', sensitive: false, note: '', createdAt: null, updatedAt: null },
      { id: 2, variableId: null, key: 'APP_ENV', value: 'staging', sensitive: false, note: '', createdAt: null, updatedAt: null },
    ]

    expect(() => serviceConfigFormToEnvironmentPayload(form)).toThrow('环境变量名称不能重复')
  })
})

describe('build configuration persistence', () => {
  it('keeps prepared build settings while image builds are disabled', () => {
    const form = createServiceCreateForm()
    Object.assign(form, {
      name: 'api',
      agentId: 'runtime-agent',
      containerBaseName: 'api',
      imageRepositoryId: 'image-repository-1',
      buildEnabled: false,
      buildAgentId: 'build-agent',
      githubInstallationId: 101,
      githubRepositoryId: 202,
      githubRepositoryFullName: 'billing/api',
      defaultGitBranch: 'release',
      dockerfilePath: 'services/api/Dockerfile',
      buildContextDir: 'services/api',
      multiPlatformBuildEnabled: true,
      buildPlatforms: ['linux/amd64', 'linux/arm64'],
      buildTimeoutMinutes: 20,
    })

    expect(serviceConfigFormToDefinitionPayload(form)).toMatchObject({
      build: {
      enabled: false,
      agent_id: 'build-agent',
      github_installation_id: 101,
      github_repository_id: 202,
      github_repository_full_name: 'billing/api',
      default_git_branch: 'release',
      dockerfile_path: 'services/api/Dockerfile',
      context_dir: 'services/api',
      multi_platform_enabled: true,
      platforms: ['linux/amd64', 'linux/arm64'],
      timeout_minutes: 20,
      },
    })
  })
})

describe('branch tracking configuration', () => {
  it('normalizes multiple branch values in environment payloads', () => {
    const form = createServiceCreateForm()
    Object.assign(form, {
      agentId: 'agent-1',
      containerBaseName: 'api',
      branchTrackingEnabled: true,
      branchMatchOperator: 'in',
      branchMatchValues: [' main ', 'main', 'release'],
    })

    expect(serviceConfigFormToEnvironmentPayload(form).branch_tracking).toEqual({
      enabled: true,
      operator: 'in',
      branches: ['main', 'release'],
    })
  })

  it('requires exactly one branch for is and is not', () => {
    const form = createServiceCreateForm()
    Object.assign(form, {
      agentId: 'agent-1',
      containerBaseName: 'api',
      branchTrackingEnabled: true,
      branchMatchOperator: 'is',
      branchMatchValues: ['main', 'release'],
    })
    expect(() => serviceConfigFormToEnvironmentPayload(form)).toThrow('必须且只能选择一个分支')
  })

  it('loads environment branch tracking into the form', () => {
    const form = serviceConfigToForm({
      branch_tracking: { enabled: true, operator: 'not_in', branches: ['main'] },
    })
    expect(form).toMatchObject({
      branchTrackingEnabled: true,
      branchMatchOperator: 'not_in',
      branchMatchValues: ['main'],
    })
  })
})
