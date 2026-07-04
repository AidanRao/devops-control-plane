import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const currentDir = dirname(fileURLToPath(import.meta.url))
const componentSource = readFileSync(resolve(currentDir, 'MonitorTab.vue'), 'utf8')

describe('MonitorTab resource charts', () => {
  it('plots memory usage as actual bytes instead of percent', () => {
    const memoryChartStart = componentSource.indexOf('memoryChart.setOption(')
    const diskChartStart = componentSource.indexOf('diskChart.setOption(')
    const memoryChartSource = componentSource.slice(memoryChartStart, diskChartStart)

    expect(memoryChartSource).toContain('values: historyItems.value.map((item) => parseMemoryBytes(item.memory_usage))')
    expect(memoryChartSource).toContain('formatBytes')
    expect(memoryChartSource).not.toContain('percentValue(item.memory_percent)')
    expect(memoryChartSource).not.toContain('`${(value ?? 0).toFixed(2)}%`')
  })

  it('shows sampled tooltip time down to seconds', () => {
    expect(componentSource).toContain('function formatTooltipTime(value: string)')
    expect(componentSource).toContain("second: '2-digit'")
    expect(componentSource).toContain('formatTooltip(params, valueFormatter)')
    expect(componentSource).toContain('formatTooltipTime(item.sampled_at)')
  })
})
