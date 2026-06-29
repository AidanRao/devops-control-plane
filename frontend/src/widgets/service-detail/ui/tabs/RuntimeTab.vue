<script setup lang="ts">
import { computed } from 'vue'
import { ElButton, ElOption, ElSelect, ElTag } from 'element-plus'
import type { ContainerLogs, ContainerResourceHistory, ContainerStatus, ServiceEnvironment } from '@/entities/service'
import LogsTab from '@/widgets/service-detail/ui/tabs/LogsTab.vue'
import MonitorTab from '@/widgets/service-detail/ui/tabs/MonitorTab.vue'

const props = defineProps<{
  environments: ServiceEnvironment[]
  environmentName: string
  containerStatus: ContainerStatus | null
  containerError: string
  resourceHistory: ContainerResourceHistory | null
  historyLoading: boolean
  historyError: string
  containerLogs: ContainerLogs | null
  logsLoading: boolean
  stopping: boolean
  restarting: boolean
  canStop: boolean
  canRestart: boolean
}>()

const emit = defineEmits<{
  'update:environmentName': [value: string]
  refreshRuntime: []
  refreshHistory: []
  refreshLogs: []
  stop: []
  restart: []
}>()

const selectedEnvironment = computed(() => {
  return props.environments.find((environment) => environment.environment_name === props.environmentName) ?? null
})

const statusText = computed(() => {
  if (!props.containerStatus) return 'Unknown'
  return props.containerStatus.exists ? props.containerStatus.status : 'Not Found'
})

function statusType(status: string): 'success' | 'warning' | 'danger' | 'info' {
  if (status === 'running') return 'success'
  if (status === 'exited' || status === 'dead' || status === 'Failed') return 'danger'
  if (status === 'Unknown') return 'warning'
  return 'info'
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
      </div>
      <div class="runtime-actions">
        <ElButton @click="emit('refreshRuntime')">刷新</ElButton>
        <ElButton :loading="stopping" :disabled="!canStop" @click="emit('stop')">停止</ElButton>
        <ElButton type="primary" :loading="restarting" :disabled="!canRestart" @click="emit('restart')">重启</ElButton>
      </div>
    </section>

    <section class="detail-section">
      <h3 class="section-title">容器详情</h3>
      <div class="overview-summary-grid">
        <div class="summary-item">
          <span>容器状态</span>
          <strong><ElTag size="small" :type="statusType(statusText)">{{ statusText }}</ElTag></strong>
        </div>
        <div class="summary-item">
          <span>容器名</span>
          <strong class="mono">{{ containerStatus?.container_name || selectedEnvironment?.container_name || '-' }}</strong>
        </div>
        <div class="summary-item">
          <span>Agent</span>
          <strong class="mono">{{ containerStatus?.agent_id || selectedEnvironment?.agent_id || '-' }}</strong>
        </div>
        <div class="summary-item">
          <span>镜像</span>
          <strong class="mono">{{ containerStatus?.image || '-' }}</strong>
        </div>
      </div>
    </section>

    <MonitorTab
      :container-status="containerStatus"
      :container-error="containerError"
      :resource-history="resourceHistory"
      :history-loading="historyLoading"
      :history-error="historyError"
      @refresh-history="emit('refreshHistory')"
    />
    <LogsTab
      :container-logs="containerLogs"
      :logs-loading="logsLoading"
      @refresh="emit('refreshLogs')"
    />
  </div>
</template>
