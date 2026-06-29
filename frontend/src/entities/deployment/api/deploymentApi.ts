import { http, type CreatedTask, type ItemsResponse } from '@/shared/api'
import type { Deployment } from '../model/types'

export async function createDeployment(
  projectId: string,
  serviceId: string,
  environmentName: string,
  imageTag: string,
): Promise<CreatedTask> {
  const { data } = await http.post<CreatedTask>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/deployments`,
    { environment_name: environmentName, image_tag: imageTag },
  )
  return data
}

export async function fetchDeployments(
  projectId: string,
  serviceId: string,
  environmentName?: string,
): Promise<Deployment[]> {
  const { data } = await http.get<ItemsResponse<Deployment>>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/deployments`,
    environmentName ? { params: { env: environmentName } } : undefined,
  )
  return data?.items ?? []
}

export async function fetchDeployment(deploymentId: string): Promise<Deployment> {
  const { data } = await http.get<Deployment>(`/api/deployments/${encodeURIComponent(deploymentId)}`)
  return data
}
