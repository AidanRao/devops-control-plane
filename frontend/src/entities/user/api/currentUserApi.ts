import { http } from '@/shared/api'
import type { CurrentUser } from '../model/types'

export async function fetchCurrentUser(): Promise<CurrentUser> {
  const { data } = await http.get<CurrentUser>('/api/auth/me')
  return data
}
