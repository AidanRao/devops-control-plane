import http from './http'

export interface ImageRegistry {
  id: string
  name: string
  registry_type: string
  registry_url: string
  username: string
  has_password: boolean
  auth_config: Record<string, string>
  created_at: string
  updated_at: string
}

export interface ImageRegistryPayload {
  name: string
  registry_type: string
  registry_url: string
  username: string
  password: string
  auth_config: Record<string, string>
}

export interface ImageRepository {
  id: string
  registry_id: string
  namespace_id: string
  namespace: string
  name: string
  registry_url: string
  full_name: string
  last_synced_at?: string | null
  created_at: string
  updated_at: string
}

export interface ImageRepositoryPayload {
  registry_id: string
  namespace: string
  name: string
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
  const { data } = await http.put<ImageRegistry>(`/api/image-registries/${encodeURIComponent(id)}`, payload)
  return data
}

export async function deleteImageRegistry(id: string) {
  await http.delete(`/api/image-registries/${encodeURIComponent(id)}`)
}

export async function fetchImageRepositories() {
  const { data } = await http.get<{ items: ImageRepository[] }>('/api/image-repositories')
  return data.items ?? []
}

export async function createImageRepository(payload: ImageRepositoryPayload) {
  const { data } = await http.post<ImageRepository>('/api/image-repositories', payload)
  return data
}

export async function deleteImageRepository(id: string) {
  await http.delete(`/api/image-repositories/${encodeURIComponent(id)}`)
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
