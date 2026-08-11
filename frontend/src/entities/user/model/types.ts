export interface CurrentUser {
  id: string
  sso_user_id: string
  email: string | null
  username: string | null
  avatar_url: string | null
}
