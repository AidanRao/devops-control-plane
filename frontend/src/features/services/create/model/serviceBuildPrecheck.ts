import type { ServiceCreateForm } from '@/features/services/config/model/serviceConfigForm'
import type { BuildPrecheckGroup } from '@/features/services/create/api/serviceBuildPrecheckApi'

export type PrecheckStatus = 'Pending' | 'Running' | 'Succeeded' | 'Failed'
export type PrecheckDisplayStatus = PrecheckStatus | 'Skipped'

export interface BuildPrecheckSnapshot {
  agentId: string
  githubInstallationId: number
  githubRepositoryId: number
  githubRepositoryFullName: string
  gitRef: string
  dockerfilePath: string
  buildContextDir: string
  multiPlatformEnabled: boolean
  platforms: string[]
}

export function buildPrecheckSnapshot(form: ServiceCreateForm): BuildPrecheckSnapshot {
  return {
    agentId: form.buildAgentId.trim(),
    githubInstallationId: form.githubInstallationId,
    githubRepositoryId: form.githubRepositoryId,
    githubRepositoryFullName: form.githubRepositoryFullName.trim(),
    gitRef: form.branchMatchValues[0]?.trim() ?? '',
    dockerfilePath: form.dockerfilePath.trim(),
    buildContextDir: form.buildContextDir.trim(),
    multiPlatformEnabled: form.multiPlatformBuildEnabled,
    platforms: form.multiPlatformBuildEnabled
      ? [...form.buildPlatforms].sort()
      : [],
  }
}

export function isPrecheckCurrent(
  form: ServiceCreateForm,
  snapshot: BuildPrecheckSnapshot | null,
): boolean {
  return snapshot !== null
    && JSON.stringify(buildPrecheckSnapshot(form)) === JSON.stringify(snapshot)
}

export function canLeaveBuildStep(
  form: ServiceCreateForm,
  status: PrecheckStatus | null,
  snapshot: BuildPrecheckSnapshot | null,
): { allowed: boolean; message?: string } {
  if (!form.buildEnabled) return { allowed: true }
  if (status === 'Running' || status === 'Pending') {
    return { allowed: false, message: '镜像构建检查仍在进行中' }
  }
  if (status !== 'Succeeded') {
    return { allowed: false, message: '请先完成并通过镜像构建检查' }
  }
  if (!isPrecheckCurrent(form, snapshot)) {
    return { allowed: false, message: '构建信息已变化，请重新检查' }
  }
  return { allowed: true }
}

export function displayGroupStatus(group: BuildPrecheckGroup): PrecheckDisplayStatus {
  const statuses = group.items.map((item) => item.status)
  if (group.status === 'Running' || statuses.includes('Running')) return 'Running'
  if (statuses.includes('Failed')) return 'Failed'
  if (statuses.length > 0 && statuses.every((status) => status === 'Succeeded')) {
    return 'Succeeded'
  }
  if (statuses.length > 0 && statuses.every((status) => status === 'Skipped')) {
    return 'Skipped'
  }
  return group.status
}
