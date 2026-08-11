import { http } from '@/shared/api'
import type { CurrentUser, SsoLogoutConfiguration } from '../model/types'

export async function fetchCurrentUser(): Promise<CurrentUser> {
  const { data } = await http.get<CurrentUser>('/api/auth/me')
  return data
}

export async function clearCurrentUserSession(): Promise<void> {
  await http.post('/auth/sso/logout')
}

export async function fetchSsoLogoutConfiguration(): Promise<SsoLogoutConfiguration> {
  const { data } = await http.get<SsoLogoutConfiguration>('/api/auth/sso-logout')
  return data
}
