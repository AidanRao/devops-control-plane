import { http, type ItemsResponse } from '@/shared/api'
import type {
  CreateDeploymentResult,
  Deployment,
  DeploymentCreationOptions,
  DeploymentRequestSource,
  ResolvedDeploymentCodeReference,
} from '../model/types'

export async function fetchDeploymentCreationOptions(
  projectId: string,
  serviceId: string,
): Promise<DeploymentCreationOptions> {
  const { data } = await http.get<DeploymentCreationOptions>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/deployment-creation-options`,
  )
  return data
}

export async function resolveDeploymentCodeReference(
  projectId: string,
  serviceId: string,
  reference: string,
): Promise<ResolvedDeploymentCodeReference> {
  const { data } = await http.post<ResolvedDeploymentCodeReference>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/deployment-code-reference/resolve`,
    { reference },
  )
  return data
}

export async function createDeploymentRequest(
  projectId: string,
  serviceId: string,
  source: DeploymentRequestSource,
  environmentName: string,
): Promise<CreateDeploymentResult> {
  const { data } = await http.post<CreateDeploymentResult>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/deployment-requests`,
    { source, environment_name: environmentName },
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
