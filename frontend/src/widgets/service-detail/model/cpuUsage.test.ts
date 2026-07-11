import { describe, expect, it } from 'vitest'
import {
  cpuLimitPercentFromDockerPercent,
  cpuUsedCoresFromDockerPercent,
  formatCpuLimitPercent,
  formatCpuCores,
} from './cpuUsage'

describe('service detail CPU usage display helpers', () => {
  it('treats docker cpu_percent as percent of one CPU core', () => {
    expect(cpuUsedCoresFromDockerPercent(10)).toBe(0.1)
    expect(formatCpuCores(cpuUsedCoresFromDockerPercent(10))).toBe('0.10')
  })

  it('uses CPU limit to calculate overview meter fill', () => {
    expect(cpuLimitPercentFromDockerPercent(10, 2)).toBe(5)
    expect(cpuLimitPercentFromDockerPercent(150, 2)).toBe(75)
    expect(formatCpuLimitPercent(cpuLimitPercentFromDockerPercent(10, 2))).toBe('5%')
  })

  it('falls back to the raw docker percent for unlimited CPU meters', () => {
    expect(cpuLimitPercentFromDockerPercent(10, 0)).toBe(10)
    expect(cpuLimitPercentFromDockerPercent(150, 0)).toBe(100)
  })
})
