import { http, type ItemsResponse } from '@/shared/api'
import type {
  ImageNamespace,
  ImageNamespacePayload,
  NamespaceRepositorySyncResponse,
  RemoteRepositoryCheckResponse,
  ImageRegistry,
  ImageRegistryCatalogItem,
  ImageRegistryPayload,
  ImageRepository,
  ImageRepositoryDetail,
  ImageRepositoryPayload,
  ImageTag,
} from '../model/types'

export async function fetchImageRegistries() {
  const { data } = await http.get<ItemsResponse<ImageRegistry>>('/api/image-registries')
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
  const { data } = await http.get<ItemsResponse<ImageRegistryCatalogItem>>(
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

export async function syncNamespaceRepositories(namespaceId: string) {
  const { data } = await http.post<NamespaceRepositorySyncResponse>(
    `/api/image-namespaces/${encodeURIComponent(namespaceId)}/sync-repositories`,
  )
  return data
}

export async function fetchImageRepositories() {
  const { data } = await http.get<ItemsResponse<ImageRepository>>('/api/image-repositories')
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

export async function checkRemoteImageRepository(payload: ImageRepositoryPayload) {
  const { data } = await http.post<RemoteRepositoryCheckResponse>(
    '/api/image-repositories/check-remote',
    payload,
  )
  return data
}

export async function createRemoteImageRepository(payload: ImageRepositoryPayload) {
  await http.post('/api/image-repositories/create-remote', payload)
}

export async function deleteRemoteImageRepository(repositoryId: string) {
  await http.post(
    `/api/image-repositories/${encodeURIComponent(repositoryId)}/delete-remote`,
  )
}

export async function fetchImageRepositoryDetail(repositoryId: string) {
  const { data } = await http.get<ImageRepositoryDetail>(
    `/api/image-repositories/${encodeURIComponent(repositoryId)}`,
  )
  return data
}

export async function fetchImageTags(repositoryId: string) {
  const { data } = await http.get<ItemsResponse<ImageTag>>(
    `/api/image-repositories/${encodeURIComponent(repositoryId)}/tags`,
  )
  return data.items ?? []
}

export async function syncImageTags(repositoryId: string) {
  const { data } = await http.post<ItemsResponse<ImageTag>>(
    `/api/image-repositories/${encodeURIComponent(repositoryId)}/sync-tags`,
  )
  return data.items ?? []
}
