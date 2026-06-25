import http from './http'

export interface ImageRegistry {
  id: string
  name: string
  registry_type: string
  registry_url: string
  auth_config: Record<string, string>
  created_at: string
  updated_at: string
}

export interface ImageRegistryPayload {
  name: string
  registry_type: string
  registry_url: string
  auth_config: Record<string, string>
}

export interface ImageNamespace {
  id: string
  registry_id: string
  name: string
  username: string
  has_password: boolean
  is_healthy: boolean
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
}

export interface ImageRepository {
  id: string
  registry_id: string
  namespace_id: string
  namespace: string
  name: string
  registry_url: string
  full_name: string
  is_healthy: boolean
  last_checked_at: string
  last_synced_at?: string | null
  created_at: string
  updated_at: string
}

export interface ImageRepositoryPayload {
  namespace_id: string
  name: string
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
}

export interface ImageTag {
  id: string
  repository_id: string
  tag: string
  platforms: ImagePlatform[]
  synced_at: string
}

export async function fetchImageRegistries() {
  const { data } = await http.get<{ items: ImageRegistry[] }>('/api/image-registries')
  return data.items ?? []
}

export async function createImageRegistry(payload: ImageRegistryPayload) {
  const { data } = await http.post<ImageRegistry>('/api/image-registries', payload)
  return data
}

export async function updateImageRegistry(id: string, payload: ImageRegistryPayload) {
  const { data } = await http.put<ImageRegistry>(
    `/api/image-registries/${encodeURIComponent(id)}`,
    payload,
  )
  return data
}

export async function fetchImageRegistryCatalog() {
  const { data } = await http.get<{ items: ImageRegistryCatalogItem[] }>(
    '/api/image-registry-catalog',
  )
  return data.items ?? []
}

export async function createImageNamespace(payload: ImageNamespacePayload) {
  const { data } = await http.post<ImageNamespace>('/api/image-namespaces', payload)
  return data
}

export async function updateImageNamespace(id: string, payload: ImageNamespacePayload) {
  const { data } = await http.put<ImageNamespace>(
    `/api/image-namespaces/${encodeURIComponent(id)}`,
    payload,
  )
  return data
}

export async function deleteImageNamespace(id: string) {
  await http.delete(`/api/image-namespaces/${encodeURIComponent(id)}`)
}

export async function fetchImageRepositories() {
  const { data } = await http.get<{ items: ImageRepository[] }>('/api/image-repositories')
  return data.items ?? []
}

export async function createImageRepository(payload: ImageRepositoryPayload) {
  const { data } = await http.post<ImageRepository>('/api/image-repositories', payload)
  return data
}

export async function updateImageRepository(id: string, payload: ImageRepositoryPayload) {
  const { data } = await http.put<ImageRepository>(
    `/api/image-repositories/${encodeURIComponent(id)}`,
    payload,
  )
  return data
}

export async function deleteImageRepository(id: string) {
  await http.delete(`/api/image-repositories/${encodeURIComponent(id)}`)
}

export async function fetchImageRepositoryDetail(repositoryId: string) {
  const { data } = await http.get<ImageRepositoryDetail>(
    `/api/image-repositories/${encodeURIComponent(repositoryId)}`,
  )
  return data
}

export async function fetchImageTags(repositoryId: string) {
  const { data } = await http.get<{ items: ImageTag[] }>(
    `/api/image-repositories/${encodeURIComponent(repositoryId)}/tags`,
  )
  return data.items ?? []
}

export async function syncImageTags(repositoryId: string) {
  const { data } = await http.post<{ items: ImageTag[] }>(
    `/api/image-repositories/${encodeURIComponent(repositoryId)}/sync-tags`,
  )
  return data.items ?? []
}
