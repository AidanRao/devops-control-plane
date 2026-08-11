<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts/core'
import {
  GridComponent,
  LegendComponent,
  TooltipComponent,
  type GridComponentOption,
  type LegendComponentOption,
  type TooltipComponentOption,
} from 'echarts/components'
import { LineChart, type LineSeriesOption } from 'echarts/charts'
import { CanvasRenderer } from 'echarts/renderers'
import type { ComposeOption, ECharts } from 'echarts/core'
import { fetchContainerResourceHistory, type ContainerResourceHistory, type ContainerStatus } from '@/entities/service'
import { UiSkeleton } from '@/shared/ui'

echarts.use([GridComponent, LegendComponent, TooltipComponent, LineChart, CanvasRenderer])

type ChartOption = ComposeOption<
  | GridComponentOption
  | LegendComponentOption
  | LineSeriesOption
  | TooltipComponentOption
>

interface ChartSeries {
  name: string
  color: string
  values: Array<number | null>
}

interface TooltipPoint {
  dataIndex?: number
  marker?: string
  seriesName?: string
  value?: unknown
}

const props = defineProps<{
  projectId: string
  serviceId: string
  environmentName: string
  containerStatus: ContainerStatus | null
  active?: boolean
}>()

const cpuChartEl = ref<HTMLDivElement | null>(null)
const memoryChartEl = ref<HTMLDivElement | null>(null)
const diskChartEl = ref<HTMLDivElement | null>(null)
const networkChartEl = ref<HTMLDivElement | null>(null)
let cpuChart: ECharts | null = null
let memoryChart: ECharts | null = null
let diskChart: ECharts | null = null
let networkChart: ECharts | null = null
let resizeObserver: ResizeObserver | null = null
let refreshTimer: number | null = null

const resourceHistory = ref<ContainerResourceHistory | null>(null)
const historyLoading = ref(false)
const historyLoaded = ref(false)
const historyError = ref('')
const historyItems = computed(() => resourceHistory.value?.items ?? [])
const hasHistory = computed(() => historyItems.value.length > 0)
const initialLoading = computed(() => historyLoading.value && !historyLoaded.value)

const memoryLimit = computed(() => {
  const latestWithLimit = [...historyItems.value].reverse().find((item) => item.memory_limit)
  return latestWithLimit?.memory_limit || props.containerStatus?.resources?.memory_limit || '-'
})

const latestCpu = computed(() => {
  const latest = latestNumber((item) => item.cpu_percent)
  return latest === null ? '-' : `${latest.toFixed(2)}%`
})

const latestMemoryUsage = computed(() => {
  const latestWithUsage = [...historyItems.value].reverse().find((item) => item.memory_usage)
  return latestWithUsage?.memory_usage || props.containerStatus?.resources?.memory_usage || '-'
})

const latestDiskRead = computed(() => formatBytes(latestNumber((item) => item.disk_read_bytes)))
const latestDiskWrite = computed(() => formatBytes(latestNumber((item) => item.disk_write_bytes)))
const latestNetworkRx = computed(() => formatBytes(latestNumber((item) => item.network_rx_bytes)))
const latestNetworkTx = computed(() => formatBytes(latestNumber((item) => item.network_tx_bytes)))

function percentValue(value?: number | null) {
  return typeof value === 'number' && Number.isFinite(value) ? Number(value.toFixed(2)) : null
}

function byteValue(value?: number | null) {
  return typeof value === 'number' && Number.isFinite(value) ? Math.max(0, Math.round(value)) : null
}

function parseMemoryBytes(value?: string | null) {
  if (!value) return null
  const match = value.trim().match(/^([\d.]+)\s*([a-zA-Z]+)?$/)
  if (!match) return null
  const amount = Number(match[1])
  if (!Number.isFinite(amount)) return null
  const unit = (match[2] || 'B').toUpperCase()
  const multipliers: Record<string, number> = {
    B: 1,
    KB: 1000,
    KIB: 1024,
    MB: 1000 ** 2,
    MIB: 1024 ** 2,
    GB: 1000 ** 3,
    GIB: 1024 ** 3,
    TB: 1000 ** 4,
    TIB: 1024 ** 4,
  }
  return Math.round(amount * (multipliers[unit] ?? 1))
}

function latestNumber(accessor: (item: ContainerResourceHistory['items'][number]) => number | null | undefined) {
  for (const item of [...historyItems.value].reverse()) {
    const value = accessor(item)
    if (typeof value === 'number' && Number.isFinite(value)) return value
  }
  return null
}

function formatBytes(value?: number | null) {
  if (typeof value !== 'number' || !Number.isFinite(value)) return '-'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let amount = Math.max(0, value)
  let unitIndex = 0
  while (amount >= 1000 && unitIndex < units.length - 1) {
    amount /= 1000
    unitIndex += 1
  }
  const digits = amount >= 100 || unitIndex === 0 ? 0 : amount >= 10 ? 1 : 2
  return `${amount.toFixed(digits)}${units[unitIndex]}`
}

function formatTooltipTime(value: string) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

function formatTime(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
  })
}

function formatTooltip(params: unknown, valueFormatter: (value?: number | null) => string) {
  const points = (Array.isArray(params) ? params : [params]) as TooltipPoint[]
  const firstPoint = points[0]
  const item = typeof firstPoint?.dataIndex === 'number' ? historyItems.value[firstPoint.dataIndex] : null
  const title = item ? formatTooltipTime(item.sampled_at) : ''
  const rows = points.map((point) => {
    const value = typeof point.value === 'number' ? valueFormatter(point.value) : '-'
    return `${point.marker ?? ''}${point.seriesName ?? ''}: ${value}`
  })
  return [title, ...rows].filter(Boolean).join('<br/>')
}

function buildLineOption(series: ChartSeries[], valueFormatter: (value?: number | null) => string, max?: number): ChartOption {
  return {
    color: series.map((item) => item.color),
    tooltip: {
      trigger: 'axis',
      formatter: (params: unknown) => formatTooltip(params, valueFormatter),
    },
    legend: {
      bottom: 0,
      right: 0,
      itemWidth: 44,
      itemHeight: 14,
      data: series.map((item) => item.name),
      textStyle: {
        color: '#111827',
      },
    },
    grid: {
      top: 32,
      right: 20,
      bottom: 42,
      left: 48,
      containLabel: true,
    },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: historyItems.value.map((item) => formatTime(item.sampled_at)),
      axisLabel: {
        color: '#64748b',
      },
      axisLine: {
        lineStyle: {
          color: '#d1d5db',
        },
      },
    },
    yAxis: {
      type: 'value',
      min: 0,
      max,
      axisLabel: {
        color: '#111827',
        formatter: (value: number) => valueFormatter(value),
      },
      splitLine: {
        lineStyle: {
          color: '#c9d1dd',
        },
      },
    },
    series: series.map((item) => ({
      name: item.name,
      type: 'line',
      smooth: false,
      showSymbol: true,
      symbolSize: 4,
      connectNulls: false,
      data: item.values,
      lineStyle: {
        width: 2,
      },
    })),
  }
}

function renderCharts() {
  if (!cpuChartEl.value || !memoryChartEl.value || !diskChartEl.value || !networkChartEl.value) return
  cpuChart ??= echarts.init(cpuChartEl.value)
  memoryChart ??= echarts.init(memoryChartEl.value)
  diskChart ??= echarts.init(diskChartEl.value)
  networkChart ??= echarts.init(networkChartEl.value)

  cpuChart.setOption(
    buildLineOption(
      [
        {
          name: 'CPU',
          color: '#2563eb',
          values: historyItems.value.map((item) => percentValue(item.cpu_percent)),
        },
      ],
      (value) => `${(value ?? 0).toFixed(2)}%`,
      100,
    ),
  )
  memoryChart.setOption(
    buildLineOption(
      [
        {
          name: 'Memory',
          color: '#2563eb',
          values: historyItems.value.map((item) => parseMemoryBytes(item.memory_usage)),
        },
      ],
      formatBytes,
    ),
  )
  diskChart.setOption(
    buildLineOption(
      [
        {
          name: 'Data read',
          color: '#2563eb',
          values: historyItems.value.map((item) => byteValue(item.disk_read_bytes)),
        },
        {
          name: 'Data write',
          color: '#b45309',
          values: historyItems.value.map((item) => byteValue(item.disk_write_bytes)),
        },
      ],
      formatBytes,
    ),
  )
  networkChart.setOption(
    buildLineOption(
      [
        {
          name: 'Data received',
          color: '#2563eb',
          values: historyItems.value.map((item) => byteValue(item.network_rx_bytes)),
        },
        {
          name: 'Data sent',
          color: '#b45309',
          values: historyItems.value.map((item) => byteValue(item.network_tx_bytes)),
        },
      ],
      formatBytes,
    ),
  )
}

function resizeCharts() {
  cpuChart?.resize()
  memoryChart?.resize()
  diskChart?.resize()
  networkChart?.resize()
}

async function renderChartsWhenReady() {
  if (props.active === false) return
  await nextTick()
  if (typeof requestAnimationFrame !== 'undefined') {
    await new Promise<void>((resolve) => requestAnimationFrame(() => resolve()))
  }
  renderCharts()
  resizeCharts()
}

function stopPolling() {
  if (refreshTimer !== null) {
    window.clearInterval(refreshTimer)
    refreshTimer = null
  }
}

async function loadHistory() {
  if (!props.projectId || !props.serviceId || !props.environmentName) return
  historyLoading.value = true
  try {
    resourceHistory.value = await fetchContainerResourceHistory(props.projectId, props.serviceId, props.environmentName)
    historyError.value = ''
  } catch (e: any) {
    resourceHistory.value = null
    historyError.value = e?.response?.data?.detail || '读取资源历史失败'
  } finally {
    historyLoading.value = false
    historyLoaded.value = true
  }
}

function startPolling() {
  stopPolling()
  void loadHistory()
  refreshTimer = window.setInterval(loadHistory, 30_000)
}

watch(historyItems, renderChartsWhenReady, { deep: true })

watch(
  () => props.active,
  (active) => {
    if (active) {
      startPolling()
    } else {
      stopPolling()
    }
  },
)

watch(
  () => props.environmentName,
  () => {
    resourceHistory.value = null
    historyLoaded.value = false
    historyError.value = ''
    if (props.active) startPolling()
  },
)

onMounted(async () => {
  await renderChartsWhenReady()
  if (props.active !== false) startPolling()
  if (typeof ResizeObserver !== 'undefined') {
    resizeObserver = new ResizeObserver(resizeCharts)
    if (cpuChartEl.value) resizeObserver.observe(cpuChartEl.value)
    if (memoryChartEl.value) resizeObserver.observe(memoryChartEl.value)
    if (diskChartEl.value) resizeObserver.observe(diskChartEl.value)
    if (networkChartEl.value) resizeObserver.observe(networkChartEl.value)
  }
  window.addEventListener('resize', resizeCharts)
})

onBeforeUnmount(() => {
  stopPolling()
  window.removeEventListener('resize', resizeCharts)
  resizeObserver?.disconnect()
  resizeObserver = null
  cpuChart?.dispose()
  memoryChart?.dispose()
  diskChart?.dispose()
  networkChart?.dispose()
  cpuChart = null
  memoryChart = null
  diskChart = null
  networkChart = null
})
</script>

<template>
  <section class="history-section">
    <div v-if="historyError" class="error-box">{{ historyError }}</div>
    <div v-else-if="initialLoading" class="chart-grid resource-history-skeleton" aria-busy="true" aria-label="正在加载资源历史">
      <div v-for="chart in 4" :key="chart" class="chart-panel" aria-hidden="true">
        <div class="chart-title"><UiSkeleton width="110px" /><UiSkeleton width="86px" /></div>
        <UiSkeleton variant="rect" height="220px" />
      </div>
    </div>
    <div v-else-if="!hasHistory" class="empty-state">暂无资源历史数据</div>
    <div v-show="hasHistory" class="chart-grid">
      <div class="chart-panel">
        <div class="chart-title">
          <strong>CPU usage:</strong>
          <span>{{ latestCpu }}</span>
        </div>
        <div ref="cpuChartEl" class="resource-chart"></div>
      </div>
      <div class="chart-panel">
        <div class="chart-title">
          <strong>Memory usage:</strong>
          <span>{{ latestMemoryUsage }} / {{ memoryLimit }}</span>
        </div>
        <div ref="memoryChartEl" class="resource-chart"></div>
      </div>
      <div class="chart-panel">
        <div class="chart-title">
          <strong>Disk read/write:</strong>
          <span>{{ latestDiskRead }} / {{ latestDiskWrite }}</span>
        </div>
        <div ref="diskChartEl" class="resource-chart"></div>
      </div>
      <div class="chart-panel">
        <div class="chart-title">
          <strong>Network I/O:</strong>
          <span>{{ latestNetworkRx }} / {{ latestNetworkTx }}</span>
        </div>
        <div ref="networkChartEl" class="resource-chart"></div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.history-section {
  margin-top: 0;
}

.chart-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0;
  background: #ffffff;
  border: 1px solid #e5e7eb;
}

.chart-panel {
  min-width: 0;
  padding: 16px 18px 12px;
  background: #ffffff;
  border-right: 1px solid #e5e7eb;
  border-bottom: 1px solid #e5e7eb;
}

.chart-panel:nth-child(2n) {
  border-right: 0;
}

.chart-panel:nth-last-child(-n + 2) {
  border-bottom: 0;
}

.chart-title {
  display: flex;
  min-width: 0;
  align-items: baseline;
  gap: 8px;
  margin-bottom: 2px;
  color: #111827;
  font-size: 14px;
  line-height: 1.3;
}

.chart-title strong {
  font-weight: 700;
}

.chart-title span {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.resource-chart {
  width: 100%;
  height: 300px;
}

.empty-state {
  padding: 40px;
  color: #9ca3af;
  text-align: center;
}

.error-box {
  padding: 12px;
  color: #dc2626;
  background: #fef2f2;
  border: 1px solid #fecaca;
  border-radius: 6px;
}

@media (max-width: 1024px) {
  .chart-grid {
    grid-template-columns: 1fr;
  }

  .chart-panel,
  .chart-panel:nth-child(2n),
  .chart-panel:nth-last-child(-n + 2) {
    border-right: 0;
    border-bottom: 1px solid #e5e7eb;
  }

  .chart-panel:last-child {
    border-bottom: 0;
  }
}

</style>
