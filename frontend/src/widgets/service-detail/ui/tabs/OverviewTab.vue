<script setup lang="ts">
import { computed } from 'vue'
import { ElTag, ElTable, ElTableColumn } from 'element-plus'
import type { Deployment } from '@/entities/deployment'
import type { ImageBuild } from '@/entities/image-build'
import type { ContainerStatus, DockerService, ServiceEnvironment } from '@/entities/service'

const props = defineProps<{
  service: DockerService | null
  deployments: Deployment[]
  imageBuilds: ImageBuild[]
  environmentStatuses: Record<string, ContainerStatus | null>
}>()

const environments = computed(() => props.service?.environments.filter((item) => item.enabled) ?? [])
const latestBuild = computed(() => props.imageBuilds[0] ?? null)
const latestDeployment = computed(() => props.deployments[0] ?? null)

function statusType(status: string): 'success' | 'warning' | 'danger' | 'info' {
  if (status === 'Succeeded' || status === 'running') return 'success'
  if (status === 'Failed' || status === 'exited' || status === 'dead') return 'danger'
  if (status === 'Running' || status === 'Pending') return 'warning'
  return 'info'
}

function latestDeploymentFor(environment: ServiceEnvironment) {
  return props.deployments.find((deployment) => deployment.environment_name === environment.environment_name)
}

function environmentStatus(environment: ServiceEnvironment) {
  return props.environmentStatuses[environment.environment_name] ?? null
}

function environmentPorts(environment: ServiceEnvironment) {
  const status = environmentStatus(environment)
  if (status?.ports.length) {
    return status.ports
      .map((port) => `${port.public_port || '-'}:${port.private_port}/${port.type}`)
      .join(', ')
  }
  return environment.ports.length ? environment.ports.join(', ') : '-'
}
</script>

<template>
  <div class="overview-content">
    <section class="detail-section">
      <h3 class="section-title">基础信息</h3>
      <div class="overview-summary-grid">
        <div class="summary-item">
          <span>服务名称</span>
          <strong>{{ service?.name || '-' }}</strong>
        </div>
        <div class="summary-item">
          <span>镜像仓库</span>
          <strong class="mono">{{ service?.image_repository || '-' }}</strong>
        </div>
        <div class="summary-item">
          <span>构建状态</span>
          <strong>{{ service?.build_enabled ? '已启用' : '未启用' }}</strong>
        </div>
        <div class="summary-item">
          <span>健康检查</span>
          <strong>{{ service?.health_check_port ? `${service.health_check_path} :${service.health_check_port}` : '跳过' }}</strong>
        </div>
      </div>
    </section>

    <div class="overview-two-column">
      <section class="detail-section">
        <h3 class="section-title">最近构建</h3>
        <div v-if="latestBuild" class="summary-list">
          <div><span>镜像标签</span><strong>{{ latestBuild.image_tag }}</strong></div>
          <div><span>分支</span><strong>{{ latestBuild.git_branch }}</strong></div>
          <div><span>状态</span><ElTag size="small" :type="statusType(latestBuild.status)">{{ latestBuild.status }}</ElTag></div>
          <div><span>时间</span><strong>{{ latestBuild.created_at }}</strong></div>
        </div>
        <div v-else class="empty-state">暂无构建记录</div>
      </section>

      <section class="detail-section">
        <h3 class="section-title">最近发布</h3>
        <div v-if="latestDeployment" class="summary-list">
          <div><span>环境</span><strong>{{ latestDeployment.environment_name }}</strong></div>
          <div><span>镜像标签</span><strong>{{ latestDeployment.image_tag }}</strong></div>
          <div><span>状态</span><ElTag size="small" :type="statusType(latestDeployment.status)">{{ latestDeployment.status }}</ElTag></div>
          <div><span>时间</span><strong>{{ latestDeployment.created_at }}</strong></div>
        </div>
        <div v-else class="empty-state">暂无发布记录</div>
      </section>
    </div>

    <section class="detail-section">
      <h3 class="section-title">环境概览</h3>
      <ElTable v-if="environments.length" :data="environments" size="small">
        <ElTableColumn prop="environment_name" label="环境" width="120" />
        <ElTableColumn label="镜像标签" min-width="140">
          <template #default="{ row }">{{ latestDeploymentFor(row)?.image_tag || '-' }}</template>
        </ElTableColumn>
        <ElTableColumn label="容器状态" width="130">
          <template #default="{ row }">
            <ElTag size="small" :type="statusType(environmentStatus(row)?.status || 'Unknown')">
              {{ environmentStatus(row)?.exists ? environmentStatus(row)?.status : 'Not Found' }}
            </ElTag>
          </template>
        </ElTableColumn>
        <ElTableColumn label="端口" min-width="180">
          <template #default="{ row }">{{ environmentPorts(row) }}</template>
        </ElTableColumn>
        <ElTableColumn prop="container_name" label="容器名" min-width="220" show-overflow-tooltip />
      </ElTable>
      <div v-else class="empty-state">暂无可用环境</div>
    </section>
  </div>
</template>
