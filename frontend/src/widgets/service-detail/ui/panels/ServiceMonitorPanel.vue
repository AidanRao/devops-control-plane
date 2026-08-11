<script setup lang="ts">
import type { ContainerStatus } from '@/entities/service'
import ResourceHistoryMonitor from '@/widgets/service-detail/ui/panels/ResourceHistoryMonitor.vue'

const props = defineProps<{
  projectId: string
  serviceId: string
  environmentName: string
  containerStatus: ContainerStatus | null
  containerError: string
  chartsOnly?: boolean
  active?: boolean
}>()
</script>

<template>
  <div class="monitor-content">
    <div v-if="containerError" class="error-box">{{ containerError }}</div>
    <div v-else-if="!containerStatus" class="empty-state">暂无容器状态</div>
    <div v-else class="monitor-section">
      <template v-if="!chartsOnly">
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
      </template>

      <ResourceHistoryMonitor
        :project-id="projectId"
        :service-id="serviceId"
        :environment-name="environmentName"
        :container-status="containerStatus"
        :active="active"
      />

      <div v-if="!chartsOnly" class="facts-grid">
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
