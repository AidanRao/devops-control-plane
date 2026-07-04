<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Refresh } from '@element-plus/icons-vue'
import { ElButton } from 'element-plus'
import * as echarts from 'echarts/core'
import {
  DataZoomComponent,
  GridComponent,
  LegendComponent,
  ToolboxComponent,
  TooltipComponent,
  type DataZoomComponentOption,
  type GridComponentOption,
  type LegendComponentOption,
  type ToolboxComponentOption,
  type TooltipComponentOption,
} from 'echarts/components'
import { LineChart, type LineSeriesOption } from 'echarts/charts'
import { CanvasRenderer } from 'echarts/renderers'
import type { ComposeOption, ECharts } from 'echarts/core'
import type { ContainerResourceHistory, ContainerStatus } from '@/entities/service'

echarts.use([DataZoomComponent, GridComponent, LegendComponent, ToolboxComponent, TooltipComponent, LineChart, CanvasRenderer])

type ChartOption = ComposeOption<
  | DataZoomComponentOption
  | GridComponentOption
  | LegendComponentOption
  | LineSeriesOption
  | ToolboxComponentOption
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
  containerStatus: ContainerStatus | null
  containerError: string
  resourceHistory: ContainerResourceHistory | null
  historyLoading: boolean
  historyError: string
}>()

const emit = defineEmits<{
  refreshHistory: []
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

const historyItems = computed(() => props.resourceHistory?.items ?? [])
const hasHistory = computed(() => historyItems.value.length > 0)

const latestSampleTime = computed(() => {
  const last = historyItems.value[historyItems.value.length - 1]
  return last ? formatDateTime(last.sampled_at) : '-'
})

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

function formatDateTime(value: string) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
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
    toolbox: {
      top: 0,
      right: 0,
      itemSize: 16,
      feature: {
        dataZoom: {
          yAxisIndex: 'none',
        },
        restore: {},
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

watch(
  historyItems,
  async () => {
    await nextTick()
    renderCharts()
  },
  { deep: true },
)

onMounted(async () => {
  await nextTick()
  renderCharts()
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
  <div class="monitor-content">
    <div v-if="containerError" class="error-box">{{ containerError }}</div>
    <div v-else-if="!containerStatus" class="empty-state">暂无容器状态</div>
    <div v-else class="monitor-section">
      <h3 class="section-title">资源统计</h3>
      <div class="resource-grid">
        <div class="resource-card">
          <div class="resource-header">
            <span>CPU</span>
            <strong>{{ containerStatus.resources?.cpu_percent ?? '-' }}%</strong>
          </div>
          <div class="resource-bar">
            <div class="bar-fill" :style="{ width: `${Math.min(Math.max(containerStatus.resources?.cpu_percent || 0, 0), 100)}%` }"></div>
          </div>
        </div>
        <div class="resource-card">
          <div class="resource-header">
            <span>内存</span>
            <strong>{{ containerStatus.resources?.memory_usage || '-' }} / {{ containerStatus.resources?.memory_limit || '-' }}</strong>
          </div>
          <div class="resource-bar">
            <div class="bar-fill" :style="{ width: `${Math.min(Math.max(containerStatus.resources?.memory_percent || 0, 0), 100)}%` }"></div>
          </div>
        </div>
      </div>

      <div class="history-section">
        <div class="history-header">
          <div>
            <h3 class="section-title">资源历史</h3>
            <p class="history-subtitle">
              最近采样：{{ latestSampleTime }}，内存上限：{{ memoryLimit }}
            </p>
          </div>
          <ElButton :icon="Refresh" :loading="historyLoading" @click="emit('refreshHistory')">刷新</ElButton>
        </div>
        <div v-if="historyError" class="error-box">{{ historyError }}</div>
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
      </div>

      <div class="facts-grid">
        <div class="fact-item">
          <span class="fact-label">启动时间</span>
          <span class="fact-value">{{ containerStatus.started_at || '-' }}</span>
        </div>
        <div class="fact-item">
          <span class="fact-label">重启次数</span>
          <span class="fact-value">{{ containerStatus.restart_count }}</span>
        </div>
        <div class="fact-item">
          <span class="fact-label">结束时间</span>
          <span class="fact-value">{{ containerStatus.finished_at || '-' }}</span>
        </div>
      </div>
    </div>
  </div>
</template>
