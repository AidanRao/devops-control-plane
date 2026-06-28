<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Refresh } from '@element-plus/icons-vue'
import { ElButton } from 'element-plus'
import * as echarts from 'echarts/core'
import { GridComponent, LegendComponent, TooltipComponent, type GridComponentOption } from 'echarts/components'
import { LineChart, type LineSeriesOption } from 'echarts/charts'
import { CanvasRenderer } from 'echarts/renderers'
import type { ComposeOption, ECharts } from 'echarts/core'
import type { ContainerResourceHistory, ContainerStatus } from '@/entities/service'

echarts.use([GridComponent, LegendComponent, TooltipComponent, LineChart, CanvasRenderer])

type ChartOption = ComposeOption<GridComponentOption | LineSeriesOption>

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
let cpuChart: ECharts | null = null
let memoryChart: ECharts | null = null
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

function percentValue(value?: number | null) {
  return typeof value === 'number' && Number.isFinite(value) ? Number(value.toFixed(2)) : null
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

function formatTime(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
  })
}

function buildLineOption(title: string, color: string, values: Array<number | null>): ChartOption {
  return {
    color: [color],
    tooltip: {
      trigger: 'axis',
      valueFormatter: (value: unknown) => (typeof value === 'number' ? `${value.toFixed(2)}%` : '-'),
    },
    legend: {
      top: 0,
      right: 0,
      data: [title],
    },
    grid: {
      top: 36,
      right: 16,
      bottom: 28,
      left: 42,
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
      max: 100,
      axisLabel: {
        color: '#64748b',
        formatter: '{value}%',
      },
      splitLine: {
        lineStyle: {
          color: '#edf2f7',
        },
      },
    },
    series: [
      {
        name: title,
        type: 'line',
        smooth: true,
        showSymbol: false,
        connectNulls: false,
        data: values,
        lineStyle: {
          width: 2,
        },
        areaStyle: {
          opacity: 0.08,
        },
      },
    ],
  }
}

function renderCharts() {
  if (!cpuChartEl.value || !memoryChartEl.value) return
  cpuChart ??= echarts.init(cpuChartEl.value)
  memoryChart ??= echarts.init(memoryChartEl.value)

  cpuChart.setOption(
    buildLineOption(
      'CPU 使用率',
      '#2563eb',
      historyItems.value.map((item) => percentValue(item.cpu_percent)),
    ),
  )
  memoryChart.setOption(
    buildLineOption(
      '内存使用率',
      '#10b981',
      historyItems.value.map((item) => percentValue(item.memory_percent)),
    ),
  )
}

function resizeCharts() {
  cpuChart?.resize()
  memoryChart?.resize()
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
  }
  window.addEventListener('resize', resizeCharts)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resizeCharts)
  resizeObserver?.disconnect()
  resizeObserver = null
  cpuChart?.dispose()
  memoryChart?.dispose()
  cpuChart = null
  memoryChart = null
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
            <div ref="cpuChartEl" class="resource-chart"></div>
          </div>
          <div class="chart-panel">
            <div ref="memoryChartEl" class="resource-chart"></div>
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
