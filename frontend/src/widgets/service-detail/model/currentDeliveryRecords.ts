import type { DeliveryRecord } from '@/entities/delivery'
import type { ContainerStatus } from '@/entities/service'

function sameCommit(left: string, right: string) {
  const normalizedLeft = left.trim().toLowerCase()
  const normalizedRight = right.trim().toLowerCase()
  if (!normalizedLeft || !normalizedRight) return false
  return normalizedLeft.startsWith(normalizedRight)
    || normalizedRight.startsWith(normalizedLeft)
}

function runtimeImage(record: DeliveryRecord) {
  if (!record.image_repository || !record.image_digest) return ''
  return `${record.image_repository}@${record.image_digest}`
}

export function currentDeliveryRecordIds(
  records: DeliveryRecord[],
  environmentStatuses: Record<string, ContainerStatus | null>,
) {
  const ids = new Set<string>()

  for (const [environment, status] of Object.entries(environmentStatuses)) {
    if (!status?.exists || !status.running) continue
    const currentCommit = status.image_build?.commit_sha || ''
    const currentRecord = records.find(record =>
      record.environment === environment
      && (
        record.source.type === 'image'
        || sameCommit(record.source.commit_sha, currentCommit)
      )
      && runtimeImage(record) === status.image,
    )
    if (currentRecord) ids.add(currentRecord.id)
  }

  return ids
}
