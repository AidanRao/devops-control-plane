import { http } from '@/shared/api'
import type { DeliveryRun } from '../model/types'

export async function fetchDeliveryRuns(projectId: string, serviceId: string): Promise<DeliveryRun[]> {
  const { data } = await http.get<{ items: DeliveryRun[] }>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/delivery-runs`,
  )
  return data?.items ?? []
}

export async function fetchDeliveryRun(deliveryRunId: string): Promise<DeliveryRun> {
  const { data } = await http.get<DeliveryRun>(`/api/delivery-runs/${encodeURIComponent(deliveryRunId)}`)
  return data
}
