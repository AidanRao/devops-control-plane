export type RegistryType = 'aliyun_acr' | 'tencent_tcr_personal'
export type HealthStatus = 'ok' | 'error' | 'unknown'

export interface ImageRegistry {
  id: string
  name: string
  registry_type: RegistryType | string
  registry_url: string
  auth_config: Record<string, string>
  created_at: string
  updated_at: string
}

export interface ImageRegistryPayload {
  name: string
  registry_type: RegistryType | string
  registry_url: string
  auth_config: Record<string, string>
}

export interface ImageNamespace {
  id: string
  registry_id: string
  name: string
  username: string
  has_password: boolean
  api_client_id: string
  has_api_client_secret: boolean
  remark: string
  is_healthy: boolean
  health_status: HealthStatus
  last_checked_at: string
  repository_count: number
  created_at: string
  updated_at: string
}

export interface ImageNamespacePayload {
  registry_id: string
  name: string
  username: string
  password: string
  api_client_id: string
  api_client_secret: string
  remark: string
}

export interface ImageRepository {
  id: string
  registry_id: string
  namespace_id: string
  namespace: string
  name: string
  registry_url: string
  full_name: string
  remark: string
  is_healthy: boolean
  health_status: HealthStatus
  last_checked_at: string
  last_synced_at?: string | null
  created_at: string
  updated_at: string
}

export interface ImageRepositoryPayload {
  namespace_id: string
  name: string
  remark: string
}

export interface RemoteRepositoryCheckResponse {
  exists: boolean
}

export interface NamespaceRepositorySyncResponse {
  items: ImageRepository[]
  created_count: number
  existing_count: number
}

export interface ImageRegistryCatalogItem extends ImageRegistry {
  namespaces: Array<ImageNamespace & { repositories: ImageRepository[] }>
}

export interface AssociatedService {
  id: string
  project_id: string
  project_name: string
  name: string
}

export interface ImageRepositoryDetail {
  repository: ImageRepository
  namespace: ImageNamespace
  registry: ImageRegistry
  services: AssociatedService[]
}

export interface ImagePlatform {
  digest: string
  platform: string
  size_bytes: number
  created_at?: string | null
  updated_at?: string | null
}

export interface ImageTag {
  id: string
  repository_id: string
  tag: string
  platforms: ImagePlatform[]
  synced_at: string
}
