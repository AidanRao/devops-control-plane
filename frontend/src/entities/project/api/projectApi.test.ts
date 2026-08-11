import { beforeEach, describe, expect, it, vi } from 'vitest'

const { get, post, patch, remove } = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  patch: vi.fn(),
  remove: vi.fn(),
}))

vi.mock('@/shared/api', () => ({
  http: { get, post, patch, delete: remove },
}))

import {
  addProjectMember,
  removeProjectMember,
  searchProjectMemberCandidates,
  transferProjectOwnership,
  updateProjectMemberRole,
} from './projectApi'

describe('project member API', () => {
  beforeEach(() => {
    get.mockReset()
    post.mockReset()
    patch.mockReset()
    remove.mockReset()
  })

  it('uses internal user ids for member mutations', async () => {
    post.mockResolvedValue({ data: { user: { id: 'internal/user' }, role: 'REPORTER' } })
    patch.mockResolvedValue({ data: { user: { id: 'internal/user' }, role: 'DEVELOPER' } })
    remove.mockResolvedValue({ data: undefined })

    await addProjectMember('project/1', { user_id: 'internal/user', role: 'REPORTER' })
    await updateProjectMemberRole('project/1', 'internal/user', 'DEVELOPER')
    await removeProjectMember('project/1', 'internal/user')

    expect(post).toHaveBeenCalledWith(
      '/api/projects/project%2F1/members',
      { user_id: 'internal/user', role: 'REPORTER' },
    )
    expect(patch).toHaveBeenCalledWith(
      '/api/projects/project%2F1/members/internal%2Fuser',
      { role: 'DEVELOPER' },
    )
    expect(remove).toHaveBeenCalledWith(
      '/api/projects/project%2F1/members/internal%2Fuser',
    )
  })

  it('searches candidates and transfers ownership with internal ids', async () => {
    get.mockResolvedValue({ data: { items: [] } })
    post.mockResolvedValue({ data: { items: [] } })

    await searchProjectMemberCandidates('project-1', 'person@example.test')
    await transferProjectOwnership('project-1', 'internal-owner-id')

    expect(get).toHaveBeenCalledWith(
      '/api/projects/project-1/member-candidates',
      { params: { query: 'person@example.test', limit: 20 } },
    )
    expect(post).toHaveBeenCalledWith(
      '/api/projects/project-1/owner-transfer',
      { new_owner_user_id: 'internal-owner-id' },
    )
  })
})
