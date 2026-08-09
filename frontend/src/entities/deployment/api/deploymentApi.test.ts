import { beforeEach, describe, expect, it, vi } from 'vitest'

const { get, post } = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
}))

vi.mock('@/shared/api', () => ({
  http: { get, post },
}))

import {
  createDeploymentRequest,
  fetchDeploymentCreationOptions,
  resolveDeploymentCodeReference,
} from './deploymentApi'

describe('deployment creation API', () => {
  beforeEach(() => {
    get.mockReset()
    post.mockReset()
  })

  it('loads modal options from the service-scoped endpoint', async () => {
    get.mockResolvedValue({ data: { git: {}, image: {}, environments: [] } })

    await fetchDeploymentCreationOptions('project/1', 'service 1')

    expect(get).toHaveBeenCalledWith(
      '/api/projects/project%2F1/services/service%201/deployment-creation-options',
    )
  })

  it('resolves a Git reference without mutating deployment state', async () => {
    post.mockResolvedValue({ data: { source: {}, environment: {} } })

    await resolveDeploymentCodeReference('project-1', 'service-1', 'main')

    expect(post).toHaveBeenCalledWith(
      '/api/projects/project-1/services/service-1/deployment-code-reference/resolve',
      { reference: 'main' },
    )
  })

  it('serializes discriminated Git and image sources', async () => {
    post.mockResolvedValue({ data: { id: 'target-1', workflowRunId: 'workflow-1' } })

    await createDeploymentRequest(
      'project-1',
      'service-1',
      {
        type: 'git',
        reference_type: 'branch',
        branch: 'main',
        commit_sha: 'a'.repeat(40),
      },
      'production',
    )

    expect(post).toHaveBeenLastCalledWith(
      '/api/projects/project-1/services/service-1/deployment-requests',
      {
        source: {
          type: 'git',
          reference_type: 'branch',
          branch: 'main',
          commit_sha: 'a'.repeat(40),
        },
        environment_name: 'production',
      },
    )
  })
})
