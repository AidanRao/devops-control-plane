import { beforeEach, describe, expect, it, vi } from 'vitest'

const { get, post } = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
}))

vi.mock('@/shared/api', () => ({
  http: { get, post },
}))

import {
  clearCurrentUserSession,
  fetchCurrentUser,
  fetchSsoLogoutConfiguration,
} from './currentUserApi'

describe('current user API', () => {
  beforeEach(() => {
    get.mockReset()
    post.mockReset()
  })

  it('loads the authoritative current-user profile', async () => {
    const user = {
      id: 'user-1',
      sso_user_id: 'sso-1',
      username: 'Aidan Rao',
      email: 'aidan@example.com',
      avatar_url: null,
    }
    get.mockResolvedValue({ data: user })

    await expect(fetchCurrentUser()).resolves.toEqual(user)
    expect(get).toHaveBeenCalledWith('/api/auth/me')
  })

  it('clears the local session before loading the SSO logout target', async () => {
    post.mockResolvedValue({ data: undefined })
    get.mockResolvedValue({
      data: {
        logout_url: 'https://sso.example.com/api/auth/logout',
        redirect_url: 'https://console.example.com/',
      },
    })

    await clearCurrentUserSession()
    await fetchSsoLogoutConfiguration()

    expect(post).toHaveBeenCalledWith('/auth/sso/logout')
    expect(get).toHaveBeenCalledWith('/api/auth/sso-logout')
  })
})
