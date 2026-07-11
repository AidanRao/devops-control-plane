function clampPercent(value: number) {
  return Math.max(0, Math.min(100, value))
}

export function cpuUsedCoresFromDockerPercent(value: number | null | undefined) {
  if (typeof value !== 'number' || !Number.isFinite(value)) return 0
  return Math.max(0, value) / 100
}

export function cpuLimitPercentFromDockerPercent(
  dockerCpuPercent: number | null | undefined,
  cpuLimit: number | null | undefined,
) {
  if (typeof dockerCpuPercent !== 'number' || !Number.isFinite(dockerCpuPercent)) return 0
  if (typeof cpuLimit === 'number' && Number.isFinite(cpuLimit) && cpuLimit > 0) {
    return clampPercent((cpuUsedCoresFromDockerPercent(dockerCpuPercent) / cpuLimit) * 100)
  }
  return clampPercent(dockerCpuPercent)
}

export function formatCpuCores(value: number) {
  return value.toFixed(2)
}

export function formatCpuLimitPercent(value: number) {
  return `${Math.round(value)}%`
}
