import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const currentDir = dirname(fileURLToPath(import.meta.url))
const componentSource = readFileSync(resolve(currentDir, 'ServiceMonitorPanel.vue'), 'utf8')
const historySource = readFileSync(resolve(currentDir, 'ResourceHistoryMonitor.vue'), 'utf8')

describe('ServiceMonitorPanel resource charts', () => {
  it('plots memory usage as actual bytes instead of percent', () => {
    const memoryChartStart = historySource.indexOf('memoryChart.setOption(')
    const diskChartStart = historySource.indexOf('diskChart.setOption(')
    const memoryChartSource = historySource.slice(memoryChartStart, diskChartStart)

    expect(memoryChartSource).toContain('values: historyItems.value.map((item) => parseMemoryBytes(item.memory_usage))')
    expect(memoryChartSource).toContain('formatBytes')
    expect(memoryChartSource).not.toContain('percentValue(item.memory_percent)')
    expect(memoryChartSource).not.toContain('`${(value ?? 0).toFixed(2)}%`')
  })

  it('shows sampled tooltip time down to seconds', () => {
    expect(historySource).toContain('function formatTooltipTime(value: string)')
    expect(historySource).toContain("second: '2-digit'")
    expect(historySource).toContain('formatTooltip(params, valueFormatter)')
    expect(historySource).toContain('formatTooltipTime(item.sampled_at)')
  })

  it('rerenders charts after a dialog becomes visible', () => {
    expect(historySource).toContain('active?: boolean')
    expect(historySource).toContain('watch(')
    expect(historySource).toContain('() => props.active')
    expect(historySource).toContain('requestAnimationFrame')
    expect(historySource).toContain('renderCharts()')
    expect(historySource).toContain('resizeCharts()')
  })

  it('keeps chart height inside the history component for body-mounted dialogs', () => {
    expect(componentSource).toContain('ResourceHistoryMonitor')
    expect(componentSource).not.toContain('ref="cpuChartEl"')
    expect(historySource).toContain('.resource-chart')
    expect(historySource).toContain('height: 300px;')
    expect(historySource).toContain('<style scoped>')
  })

  it('keeps history charts simple without extra header or toolbox controls', () => {
    expect(historySource).not.toContain('<h3 class="section-title">资源历史</h3>')
    expect(historySource).not.toContain('最近采样')
    expect(historySource).not.toContain('内存上限')
    expect(historySource).not.toContain('ToolboxComponent')
    expect(historySource).not.toContain('toolbox:')
    expect(historySource).not.toContain('dataZoom')
    expect(historySource).not.toContain('restore')
  })

  it('lets the history component own polling and API refreshes', () => {
    expect(historySource).toContain('fetchContainerResourceHistory')
    expect(historySource).toContain('window.setInterval(loadHistory, 30_000)')
    expect(historySource).toContain('window.clearInterval')
    expect(historySource).toContain('() => props.environmentName')
    expect(componentSource).toContain(':project-id="projectId"')
    expect(componentSource).toContain(':service-id="serviceId"')
    expect(componentSource).toContain(':environment-name="environmentName"')
    expect(componentSource).not.toContain(':resource-history="resourceHistory"')
    expect(componentSource).not.toContain(':history-loading="historyLoading"')
    expect(componentSource).not.toContain(':history-error="historyError"')
  })
})
