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
