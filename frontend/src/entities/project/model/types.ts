export interface Project {
  id: string
  name: string
  slug: string
  description: string
  created_at: string
  updated_at: string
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
