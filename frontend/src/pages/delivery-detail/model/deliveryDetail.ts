import type { WorkflowNodeRun } from '@/entities/workflow'

export function imageAddress(
  resolvedImage?: string | null,
  imageTag?: string | null,
): string {
  if (!resolvedImage) return 'Waiting for image build'
  if (!imageTag) return resolvedImage
  const suffix = `:${imageTag}`
  return resolvedImage.endsWith(suffix)
    ? resolvedImage.slice(0, -suffix.length)
    : resolvedImage
}

export function machineDisplayName(
  machineId: string | null | undefined,
  machines: Array<{ device_id: string; remark?: string | null }>,
): string {
  if (!machineId) return '—'
  const remark = machines
    .find(machine => machine.device_id === machineId)
    ?.remark
    ?.trim()
  return remark || 'Unnamed machine'
}

export function orderWorkflowNodes(nodes: WorkflowNodeRun[]): WorkflowNodeRun[] {
  const nodesByKey = new Map(nodes.map(node => [node.key, node]))
  const remaining = new Set(nodes.map(node => node.key))
  const ordered: WorkflowNodeRun[] = []

  while (remaining.size) {
    const ready = nodes.filter(node => remaining.has(node.key)
      && node.dependencies.every(dependency => !nodesByKey.has(dependency) || !remaining.has(dependency)))

    if (!ready.length) {
      // Preserve every node even if malformed workflow data contains a cycle.
      return [...ordered, ...nodes.filter(node => remaining.has(node.key))]
    }

    ready.sort((left, right) => {
      const leftStartedAt = left.started_at ? new Date(left.started_at).getTime() : Number.POSITIVE_INFINITY
      const rightStartedAt = right.started_at ? new Date(right.started_at).getTime() : Number.POSITIVE_INFINITY
      return leftStartedAt - rightStartedAt
    })
    for (const node of ready) {
      ordered.push(node)
      remaining.delete(node.key)
    }
  }

  return ordered
}

export function workflowStepLabel(key: string): string {
  const words = key
    .replace(/:/g, ' · ')
    .replace(/[_-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
  return words ? `${words.charAt(0).toUpperCase()}${words.slice(1)}` : key
}
