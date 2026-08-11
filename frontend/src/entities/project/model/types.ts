export interface Project {
  id: string
  name: string
  slug: string
  description: string
  created_at: string
  updated_at: string
  current_user_role: ProjectRole
  permissions: ProjectPermission[]
}

export type ProjectRole = 'OWNER' | 'DEVELOPER' | 'REPORTER'
export type ProjectPermission =
  | 'project.read'
  | 'project.write'
  | 'project.delete'
  | 'project.members.manage'
  | 'project.owner.transfer'

export interface UserSummary {
  id: string
  sso_user_id: string
  email: string | null
  username: string | null
  avatar_url: string | null
}

export interface ProjectMember {
  user: UserSummary
  role: ProjectRole
  created_at: string
  updated_at: string
}

export interface ProjectMemberPayload {
  user_id: string
  role: Exclude<ProjectRole, 'OWNER'>
}

export interface ProjectPayload {
  name: string
  description: string
}

export interface ProjectEnvironment {
  id: string
  project_id: string
  name: string
  is_default: boolean
  created_at: string
  updated_at: string
}

export interface ProjectEnvironmentPayload {
  name: string
}

export function hasProjectPermission(
  project: Project | null | undefined,
  permission: ProjectPermission,
) {
  return project?.permissions.includes(permission) ?? false
}
