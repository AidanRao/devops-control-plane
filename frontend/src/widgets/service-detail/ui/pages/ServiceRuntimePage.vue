<script setup lang="ts">
import { computed, ref } from 'vue'
import { Activity, CalendarClock, ChartNoAxesCombined, ChevronRight, Clock3, Container, GitBranch, GitCommitHorizontal, MapPin, Network, Server, Terminal } from 'lucide-vue-next'
import { ElButton, ElOption, ElSelect, ElTag } from 'element-plus'
import type { ContainerLogs, ContainerStatus, ServiceEnvironment } from '@/entities/service'
import ServiceLogsPanel from '@/widgets/service-detail/ui/panels/ServiceLogsPanel.vue'
import ServiceMonitorPanel from '@/widgets/service-detail/ui/panels/ServiceMonitorPanel.vue'
import { UiModal } from '@/shared/ui'

const props = withDefaults(defineProps<{
  projectId: string
  serviceId: string
  environments: ServiceEnvironment[]
  environmentName: string
  containerStatus: ContainerStatus | null
  containerError: string
  containerLogs: ContainerLogs | null
  logsLoading: boolean
  stopping: boolean
  restarting: boolean
  canStop: boolean
  canRestart: boolean
  readOnly?: boolean
}>(), { readOnly: false })

const emit = defineEmits<{
  'update:environmentName': [value: string]
  refreshRuntime: []
  refreshLogs: []
  stop: []
  restart: []
}>()

const selectedEnvironment = computed(() => {
  return props.environments.find((environment) => environment.environment_name === props.environmentName) ?? null
})

const monitorDialogVisible = ref(false)
const monitorDialogOpened = ref(false)

const statusText = computed(() => {
  if (!props.containerStatus) return 'Unknown'
  return props.containerStatus.exists ? props.containerStatus.status : 'Not Found'
})

const isRunning = computed(() => props.containerStatus?.running || statusText.value === 'running')

const containerName = computed(() => {
  return props.containerStatus?.container_name || selectedEnvironment.value?.container_name || '-'
})

const nodeLabel = computed(() => {
  const id = props.containerStatus?.agent_id || selectedEnvironment.value?.agent_id || '-'
  const remark = selectedEnvironment.value?.remark?.trim()
  return remark && id !== '-' ? `${id}（${remark}）` : id
})

const imageLabel = computed(() => compactImageName(props.containerStatus?.image || '-'))

const commandLabel = computed(() => {
  return props.containerStatus?.command || '-'
})

const imageBuildInfo = computed(() => props.containerStatus?.image_build ?? null)

const imageBuildCommitLabel = computed(() => {
  const info = imageBuildInfo.value
  if (!info?.commit_sha) return '-'
  return shortCommit(info.commit_sha)
})

const imageBuildCommitMessage = computed(() => {
  return imageBuildInfo.value?.commit_info?.trim() || ''
})

const portLabel = computed(() => {
  const ports = props.containerStatus?.ports ?? []
  if (ports.length > 0) {
    return ports
      .map((port) => {
        const host = [port.public_address, port.public_port].filter(Boolean).join(':') || port.public_port
        const target = [port.private_port, port.type].filter(Boolean).join('/')
        return host ? `${host} -> ${target}` : target
      })
      .filter(Boolean)
      .join('，')
  }
  return selectedEnvironment.value?.ports
    ?.map((port) => `${port.host_port}:${port.container_port}`)
    .join('，') || '-'
})

const startedAtLabel = computed(() => formatDateTime(props.containerStatus?.started_at || ''))
const uptimeLabel = computed(() => formatDurationSince(props.containerStatus?.started_at || ''))
const sampledAtLabel = computed(() => formatDateTime(props.containerStatus?.sampled_at || ''))

const cpuLabel = computed(() => {
  const value = props.containerStatus?.resources?.cpu_percent
  return typeof value === 'number' && Number.isFinite(value) ? `${value.toFixed(1)}%` : '-'
})

const memoryLabel = computed(() => {
  const resources = props.containerStatus?.resources
  if (!resources) return '-'
  const percent = typeof resources.memory_percent === 'number' && Number.isFinite(resources.memory_percent)
    ? ` (${resources.memory_percent.toFixed(1)}%)`
    : ''
  return `${resources.memory_usage || '-'} / ${resources.memory_limit || '-'}${percent}`
})

const memoryPercent = computed(() => clampPercent(props.containerStatus?.resources?.memory_percent))

const detailItems = computed(() => [
  { label: '启动时间', value: startedAtLabel.value, icon: CalendarClock, tone: 'purple' },
  { label: 'image', value: imageLabel.value, icon: Server, tone: 'indigo', wide: true },
  { label: '启动命令', value: commandLabel.value, icon: Terminal, tone: 'teal' },
  { label: '暴露端口', value: portLabel.value, icon: Network, tone: 'sky' },
  { label: '节点', value: nodeLabel.value, icon: MapPin, tone: 'orange' },
])

function statusType(status: string): 'success' | 'warning' | 'danger' | 'info' {
  if (status === 'running') return 'success'
  if (status === 'exited' || status === 'dead' || status === 'Failed') return 'danger'
  if (status === 'Unknown') return 'warning'
  return 'info'
}

function clampPercent(value?: number | null) {
  return typeof value === 'number' && Number.isFinite(value) ? Math.min(Math.max(value, 0), 100) : 0
}

function compactImageName(value: string) {
  const parts = value.split('/')
  return parts[parts.length - 1] || value
}

function shortCommit(value: string) {
  return value.slice(0, 7)
}

function formatDateTime(value: string) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

function formatDurationSince(value: string) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '-'
  const totalSeconds = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000))
  const days = Math.floor(totalSeconds / 86400)
  const hours = Math.floor((totalSeconds % 86400) / 3600)
  const minutes = Math.floor((totalSeconds % 3600) / 60)
  const seconds = totalSeconds % 60
  if (days > 0) return `${days}d ${hours}h ${minutes}m`
  if (hours > 0) return `${hours}h ${minutes}m ${seconds}s`
  if (minutes > 0) return `${minutes}m ${seconds}s`
  return `${seconds}s`
}
</script>

<template>
  <div class="runtime-content">
    <section class="detail-section runtime-toolbar">
      <div>
        <h3 class="section-title">运行环境</h3>
        <ElSelect
          :model-value="environmentName"
          style="width: 160px"
          @update:model-value="(value: string) => emit('update:environmentName', value)"
        >
          <ElOption
            v-for="environment in environments"
            :key="environment.environment_name"
            :label="environment.environment_name"
            :value="environment.environment_name"
          />
        </ElSelect>
        <div v-if="containerStatus?.sampled_at" class="runtime-snapshot-meta">
          <span>数据更新于 {{ sampledAtLabel }}</span>
          <ElTag v-if="containerStatus.is_stale" size="small" type="warning">数据已过期</ElTag>
          <ElTag v-else-if="containerStatus.data_source === 'live'" size="small" type="success">实时</ElTag>
        </div>
      </div>
      <div class="runtime-actions">
        <ElButton @click="emit('refreshRuntime')">刷新</ElButton>
        <ElButton v-if="!readOnly" :loading="stopping" :disabled="!canStop" @click="emit('stop')">停止</ElButton>
        <ElButton v-if="!readOnly" type="primary" :loading="restarting" :disabled="!canRestart" @click="emit('restart')">重启</ElButton>
      </div>
    </section>

    <section class="runtime-overview-card">
      <div class="runtime-overview-layout">
        <aside class="runtime-status-panel">
          <div class="runtime-hero-icon">
            <Container :size="42" />
          </div>
          <strong class="runtime-status-name mono">{{ containerName }}</strong>
          <ElTag size="small" :type="statusType(statusText)" effect="light">
            {{ statusText }}
          </ElTag>
          <div class="runtime-status-health" :class="{ 'is-ok': isRunning }">
            <Activity :size="17" />
            <span>健康检查{{ isRunning ? '正常' : '异常' }}</span>
          </div>
          <div class="runtime-status-divider"></div>
          <div class="runtime-status-uptime">
            <div class="runtime-status-uptime-icon">
              <Clock3 :size="22" />
            </div>
            <div>
              <span>运行时长</span>
              <strong class="mono">{{ uptimeLabel }}</strong>
            </div>
          </div>
        </aside>

        <div class="runtime-info-column">
          <div class="runtime-info-grid">
            <div
              v-for="item in detailItems"
              :key="item.label"
              class="runtime-detail-item"
              :class="[`is-${item.tone}`, { 'is-wide': item.wide }]"
            >
              <div class="runtime-detail-icon">
                <component :is="item.icon" :size="20" />
              </div>
              <div class="runtime-detail-copy">
                <span>{{ item.label }}</span>
                <strong class="mono">{{ item.value }}</strong>
              </div>
            </div>
          </div>
          <div v-if="imageBuildInfo" class="runtime-build-info">
            <span class="runtime-build-label">构建来源</span>
            <div class="runtime-build-row">
              <GitBranch :size="16" />
              <strong class="runtime-build-pill mono">{{ imageBuildInfo.git_branch || '-' }}</strong>
            </div>
            <div class="runtime-build-row">
              <GitCommitHorizontal :size="16" />
              <strong class="runtime-build-pill mono">{{ imageBuildCommitLabel }}</strong>
              <span v-if="imageBuildCommitMessage" class="runtime-build-message">{{ imageBuildCommitMessage }}</span>
            </div>
          </div>
        </div>
      </div>

      <div class="runtime-resource-strip">
        <div class="runtime-resource-group">
          <div class="runtime-resource-title">
            <ChartNoAxesCombined :size="16" />
            <strong>资源使用</strong>
          </div>
          <span class="runtime-resource-separator"></span>
          <div class="runtime-resource-meter is-cpu">
            <span>CPU</span>
            <strong>{{ cpuLabel }}</strong>
          </div>
          <span class="runtime-resource-separator"></span>
          <div class="runtime-resource-meter is-memory">
            <span>内存</span>
            <strong>{{ memoryLabel }}</strong>
            <div class="runtime-mini-bar">
              <i :style="{ width: `${memoryPercent}%` }"></i>
            </div>
          </div>
        </div>
        <ElButton link type="primary" class="runtime-monitor-button" @click="monitorDialogVisible = true">
          查看监控
          <ChevronRight :size="16" />
        </ElButton>
      </div>
    </section>

    <UiModal
      v-model:open="monitorDialogVisible"
      title="资源监控"
      size="xl"
      @opened="monitorDialogOpened = true"
      @closed="monitorDialogOpened = false"
    >
      <ServiceMonitorPanel
        :project-id="projectId"
        :service-id="serviceId"
        :environment-name="environmentName"
        :container-status="containerStatus"
        :container-error="containerError"
        :charts-only="true"
        :active="monitorDialogOpened"
      />
    </UiModal>

    <ServiceLogsPanel
      :container-logs="containerLogs"
      :logs-loading="logsLoading"
      @refresh="emit('refreshLogs')"
    />
  </div>
</template>
