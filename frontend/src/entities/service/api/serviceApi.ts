import { http, type ItemsResponse } from '@/shared/api'
import type {
  ContainerActionResponse,
  ContainerLogs,
  ContainerResourceHistory,
  ContainerStatus,
  DockerService,
  ParsedComposeServiceConfig,
  ServicePayload,
} from '../model/types'

export async function fetchServices(projectId: string): Promise<DockerService[]> {
  const { data } = await http.get<ItemsResponse<DockerService>>(
    `/api/projects/${encodeURIComponent(projectId)}/services`,
  )
  return data?.items ?? []
}

export async function createService(
  projectId: string,
  payload: ServicePayload,
): Promise<DockerService> {
  const { data } = await http.post<DockerService>(
    `/api/projects/${encodeURIComponent(projectId)}/services`,
    payload,
  )
  return data
}

export async function parseComposeServiceConfig(
  projectId: string,
  content: string,
): Promise<ParsedComposeServiceConfig> {
  const { data } = await http.post<ParsedComposeServiceConfig>(
    `/api/projects/${encodeURIComponent(projectId)}/services/compose/parse`,
    { content },
  )
  return data
}

export async function updateService(
  projectId: string,
  serviceId: string,
  payload: ServicePayload,
): Promise<DockerService> {
  const { data } = await http.put<DockerService>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}`,
    payload,
  )
  return data
}

export async function fetchService(projectId: string, serviceId: string): Promise<DockerService> {
  const { data } = await http.get<DockerService>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}`,
  )
  return data
}

export async function fetchContainerStatus(
  projectId: string,
  serviceId: string,
): Promise<ContainerStatus> {
  const { data } = await http.get<ContainerStatus>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container`,
  )
  return data
}

export async function fetchContainerResourceHistory(
  projectId: string,
  serviceId: string,
): Promise<ContainerResourceHistory> {
  const { data } = await http.get<ContainerResourceHistory>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/resources/history`,
  )
  return data
}

export async function fetchContainerLogs(
  projectId: string,
  serviceId: string,
): Promise<ContainerLogs> {
  const { data } = await http.get<ContainerLogs>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/logs`,
  )
  return data
}

export async function stopServiceContainer(
  projectId: string,
  serviceId: string,
): Promise<ContainerActionResponse> {
  const { data } = await http.post<ContainerActionResponse>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/stop`,
  )
  return data
}

export async function startServiceContainer(
  projectId: string,
  serviceId: string,
): Promise<ContainerActionResponse> {
  const { data } = await http.post<ContainerActionResponse>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/start`,
  )
  return data
}

export async function restartServiceContainer(
  projectId: string,
  serviceId: string,
): Promise<ContainerActionResponse> {
  const { data } = await http.post<ContainerActionResponse>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/restart`,
  )
  return data
}

export async function deleteServiceContainer(
  projectId: string,
  serviceId: string,
): Promise<ContainerActionResponse> {
  const { data } = await http.post<ContainerActionResponse>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/delete`,
  )
  return data
}
