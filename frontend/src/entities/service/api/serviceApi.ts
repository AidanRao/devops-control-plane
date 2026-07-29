import { http, type ItemsResponse } from '@/shared/api'
import type {
  ContainerActionResponse,
  ContainerLogs,
  ContainerResourceHistory,
  ContainerStatus,
  DockerService,
  CreateServiceEnvironmentPayload,
  ComposeServiceDraft,
  ServiceEnvironment,
  ServiceEnvironmentPayload,
  ServiceCreatePayload,
  ServiceDefinitionPayload,
} from '../model/types'

function envOptions(environmentName?: string) {
  return environmentName ? { params: { env: environmentName } } : undefined
}

export async function fetchServices(projectId: string): Promise<DockerService[]> {
  const { data } = await http.get<ItemsResponse<DockerService>>(
    `/api/projects/${encodeURIComponent(projectId)}/services`,
  )
  return data?.items ?? []
}

export async function createService(
  projectId: string,
  payload: ServiceCreatePayload,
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
): Promise<ComposeServiceDraft> {
  const { data } = await http.post<ComposeServiceDraft>(
    `/api/projects/${encodeURIComponent(projectId)}/services/compose/parse`,
    { content },
  )
  return data
}

export async function updateService(
  projectId: string,
  serviceId: string,
  payload: ServiceDefinitionPayload,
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
  environmentName?: string,
): Promise<ContainerStatus> {
  const { data } = await http.get<ContainerStatus>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container`,
    envOptions(environmentName),
  )
  return data
}

export async function refreshContainerStatus(
  projectId: string,
  serviceId: string,
  environmentName?: string,
): Promise<ContainerStatus> {
  const { data } = await http.post<ContainerStatus>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/refresh`,
    undefined,
    envOptions(environmentName),
  )
  return data
}

export async function fetchContainerResourceHistory(
  projectId: string,
  serviceId: string,
  environmentName?: string,
): Promise<ContainerResourceHistory> {
  const { data } = await http.get<ContainerResourceHistory>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/resources/history`,
    envOptions(environmentName),
  )
  return data
}

export async function fetchContainerLogs(
  projectId: string,
  serviceId: string,
  environmentName?: string,
): Promise<ContainerLogs> {
  const { data } = await http.get<ContainerLogs>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/logs`,
    envOptions(environmentName),
  )
  return data
}

export async function stopServiceContainer(
  projectId: string,
  serviceId: string,
  environmentName?: string,
): Promise<ContainerActionResponse> {
  const { data } = await http.post<ContainerActionResponse>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/stop`,
    undefined,
    envOptions(environmentName),
  )
  return data
}

export async function startServiceContainer(
  projectId: string,
  serviceId: string,
  environmentName?: string,
): Promise<ContainerActionResponse> {
  const { data } = await http.post<ContainerActionResponse>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/start`,
    undefined,
    envOptions(environmentName),
  )
  return data
}

export async function restartServiceContainer(
  projectId: string,
  serviceId: string,
  environmentName?: string,
): Promise<ContainerActionResponse> {
  const { data } = await http.post<ContainerActionResponse>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/restart`,
    undefined,
    envOptions(environmentName),
  )
  return data
}

export async function deleteServiceContainer(
  projectId: string,
  serviceId: string,
  environmentName?: string,
): Promise<ContainerActionResponse> {
  const { data } = await http.post<ContainerActionResponse>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/delete`,
    undefined,
    envOptions(environmentName),
  )
  return data
}

export async function createServiceEnvironment(
  projectId: string,
  serviceId: string,
  payload: CreateServiceEnvironmentPayload,
): Promise<ServiceEnvironment> {
  const { data } = await http.post<ServiceEnvironment>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/environments`,
    payload,
  )
  return data
}

export async function updateServiceEnvironment(
  projectId: string,
  serviceId: string,
  environmentName: string,
  payload: ServiceEnvironmentPayload,
): Promise<ServiceEnvironment> {
  const { data } = await http.put<ServiceEnvironment>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/environments/${encodeURIComponent(environmentName)}`,
    payload,
  )
  return data
}

export async function deleteServiceEnvironment(
  projectId: string,
  serviceId: string,
  environmentName: string,
): Promise<void> {
  await http.delete(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/environments/${encodeURIComponent(environmentName)}`,
  )
}
