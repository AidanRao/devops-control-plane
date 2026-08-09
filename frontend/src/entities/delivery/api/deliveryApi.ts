import { http } from '@/shared/api'
import type {
  DeliveryRecordDetail,
  DeliveryRecordFilters,
  DeliveryRecordPage,
  DeliveryRecordStatus,
  DeliveryRun,
  RedeployDeliveryRecordResult,
  RedeployImageStrategy,
  RollbackConfigStrategy,
  RollbackPreview,
} from '../model/types'

const DELIVERY_STATE_BY_STATUS: Record<DeliveryRecordStatus, string> = {
  Ready: 'READY',
  Error: 'ERROR',
  Running: 'BUILDING',
  Pending: 'INITIALIZING',
  Canceled: 'BLOCKED',
}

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

export async function fetchDeliveryRecords(
  projectId: string,
  serviceId: string,
  filters: DeliveryRecordFilters = {},
): Promise<DeliveryRecordPage> {
  const params = new URLSearchParams()
  params.set('page', String(filters.page ?? 1))
  params.set('page_size', String(filters.pageSize ?? 10))
  for (const branch of filters.branches ?? []) params.append('branch', branch)
  for (const environment of filters.environments ?? []) params.append('environment', environment)
  if (filters.statuses) {
    params.set(
      'state',
      filters.statuses.length
        ? filters.statuses.map(status => DELIVERY_STATE_BY_STATUS[status]).join(',')
        : 'empty',
    )
  }
  if (filters.pushedFrom) params.set('pushed_from', filters.pushedFrom)
  if (filters.pushedTo) params.set('pushed_to', filters.pushedTo)
  const { data } = await http.get<DeliveryRecordPage>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/delivery-records?${params.toString()}`,
  )
  return data
}

export async function fetchDeliveryRecord(deliveryTargetId: string): Promise<DeliveryRecordDetail> {
  const { data } = await http.get<DeliveryRecordDetail>(
    `/api/delivery-records/${encodeURIComponent(deliveryTargetId)}`,
  )
  return data
}

export async function redeployDeliveryRecord(
  deliveryTargetId: string,
  imageStrategy: RedeployImageStrategy,
): Promise<RedeployDeliveryRecordResult> {
  const { data } = await http.post<RedeployDeliveryRecordResult>(
    `/api/delivery-records/${encodeURIComponent(deliveryTargetId)}/redeploy`,
    { image_strategy: imageStrategy },
  )
  return data
}

export async function deleteDeliveryRecord(deliveryTargetId: string): Promise<void> {
  await http.delete(`/api/delivery-records/${encodeURIComponent(deliveryTargetId)}`)
}

export async function fetchRollbackPreview(
  deliveryTargetId: string,
): Promise<RollbackPreview> {
  const { data } = await http.get<RollbackPreview>(
    `/api/delivery-records/${encodeURIComponent(deliveryTargetId)}/rollback-preview`,
  )
  return data
}

export async function rollbackDeliveryRecord(
  deliveryTargetId: string,
  configStrategy: RollbackConfigStrategy,
  requestId: string,
): Promise<RedeployDeliveryRecordResult> {
  const { data } = await http.post<RedeployDeliveryRecordResult>(
    `/api/delivery-records/${encodeURIComponent(deliveryTargetId)}/rollback`,
    { config_strategy: configStrategy },
    { headers: { 'Idempotency-Key': requestId } },
  )
  return data
}
