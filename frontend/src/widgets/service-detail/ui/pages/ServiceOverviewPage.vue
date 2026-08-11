<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { ElButton, ElTag } from 'element-plus'
import { notify } from '@/shared/lib/uiFeedback'
import { UiMenu, UiMenuItem, UiSkeleton } from '@/shared/ui'
import {
  ArrowRight,
  CircleCheck,
  Clock,
  Document,
  DocumentCopy,
  InfoFilled,
  MoreFilled,
  RefreshRight,
  Tickets,
  Upload,
  View,
  Warning,
} from '@element-plus/icons-vue'
import { GitBranch, GitCommitHorizontal } from 'lucide-vue-next'
import type { Deployment } from '@/entities/deployment'
import type { ImageBuild } from '@/entities/image-build'
import type { ContainerStatus, DockerService, ServiceEnvironment } from '@/entities/service'
import {
  cpuLimitPercentFromDockerPercent,
  cpuUsedCoresFromDockerPercent,
  formatCpuLimitPercent,
  formatCpuCores,
} from '../../model/cpuUsage'

const props = withDefaults(defineProps<{
  service: DockerService | null
  deployments: Deployment[]
  imageBuilds: ImageBuild[]
  environmentStatuses: Record<string, ContainerStatus | null>
  initialLoading?: boolean
  restarting?: boolean
  readOnly?: boolean
}>(), { initialLoading: false, readOnly: false })

const emit = defineEmits<{
  (e: 'view-all-deployments'): void
  (e: 'view-all-builds'): void
  (e: 'view-logs', environmentName: string): void
  (e: 'view-deployments', environmentName: string): void
  (e: 'restart-environment', environmentName: string): void
  (e: 'configure-environment', environmentName: string): void
  (e: 'stop-environment', environmentName: string): void
}>()

const router = useRouter()
const environments = computed(() => props.service?.environments ?? [])
const loadingEnvironment: ServiceEnvironment = {
  id: '__loading__',
  project_id: '',
  service_id: '',
  environment_name: '',
  agent_id: '',
  container_base_name: '',
  container_name: '',
  remark: '',
  ports: [],
  env: [],
  volumes: [],
  memory_limit_mb: 0,
  cpu_limit: 0,
  restart_policy: '',
  branch_tracking: { enabled: false, operator: 'is', branches: [] },
  network_ids: [],
  networks: [],
  created_at: '',
  updated_at: '',
}
const overviewEnvironments = computed<ServiceEnvironment[]>(() => (
  props.initialLoading && environments.value.length === 0 ? [loadingEnvironment] : environments.value
))
const isLoadingEnvironment = (environment: ServiceEnvironment) => environment.id === loadingEnvironment.id
const latestBuild = computed(() => props.imageBuilds[0] ?? null)
const latestDeployment = computed(() => props.deployments[0] ?? null)
const recentBuilds = computed(() => props.imageBuilds.slice(0, 3))
const recentDeployments = computed(() => props.deployments.slice(0, 3))

function statusType(status: string): 'success' | 'warning' | 'danger' | 'info' {
  if (status === 'Succeeded' || status === 'running') return 'success'
  if (status === 'Failed' || status === 'exited' || status === 'dead') return 'danger'
  if (status === 'Running' || status === 'Pending' || status === 'Unknown') return 'warning'
  return 'info'
}

function latestDeploymentFor(environment: ServiceEnvironment) {
  return props.deployments.find((deployment) => deployment.environment_name === environment.environment_name)
}

function environmentStatus(environment: ServiceEnvironment) {
  return props.environmentStatuses[environment.environment_name] ?? null
}

function displayStatus(environment: ServiceEnvironment) {
  const status = environmentStatus(environment)
  if (!status) return 'Unknown'
  return status.exists ? status.status : 'Not Found'
}

function sampledAtLabel(environment: ServiceEnvironment) {
  return formatMinuteTime(environmentStatus(environment)?.sampled_at)
}

function displayImage(environment: ServiceEnvironment) {
  const status = environmentStatus(environment)
  const deployment = latestDeploymentFor(environment)
  const image = deployment?.resolved_image
    || (deployment?.image_tag && props.service?.image_repository
      ? `${props.service.image_repository}:${deployment.image_tag}`
      : '')
    || status?.image
    || ''
  if (!image) return '-'
  return image.split('/').pop() || image
}

function memoryText(environment: ServiceEnvironment) {
  const status = environmentStatus(environment)
  const usage = status?.resources?.memory_usage || '-'
  const limit = status?.resources?.memory_limit || (
    environment.memory_limit_mb > 0 ? `${environment.memory_limit_mb} MB` : '不限制'
  )
  return `${usage} / ${limit}`
}

function memoryPercent(environment: ServiceEnvironment) {
  const value = environmentStatus(environment)?.resources?.memory_percent
  return typeof value === 'number' && Number.isFinite(value) ? Math.max(0, Math.min(100, value)) : 0
}

function cpuUsedCores(environment: ServiceEnvironment) {
  const value = environmentStatus(environment)?.resources?.cpu_percent
  return cpuUsedCoresFromDockerPercent(value)
}

function cpuMeterPercent(environment: ServiceEnvironment) {
  const value = environmentStatus(environment)?.resources?.cpu_percent
  return cpuLimitPercentFromDockerPercent(value, cpuLimit(environment))
}

function cpuLimit(environment: ServiceEnvironment) {
  const value = environmentStatus(environment)?.resources?.cpu_limit ?? environment.cpu_limit
  return typeof value === 'number' && Number.isFinite(value) && value > 0 ? value : 0
}

function cpuLimitText(environment: ServiceEnvironment) {
  const value = cpuLimit(environment)
  if (!value) return '不限制'
  return `${Number.isInteger(value) ? value : value.toFixed(2)} vCPU`
}

function lastDeployTime(environment: ServiceEnvironment) {
  const deployment = latestDeploymentFor(environment)
  return formatMinuteTime(deployment?.finished_at || deployment?.started_at || deployment?.created_at)
}

function formatMinuteTime(value?: string | null) {
  if (!value) return '-'
  const normalized = /(?:Z|[+-]\d{2}:\d{2})$/i.test(value) ? value : `${value}Z`
  const date = new Date(normalized)
  if (Number.isNaN(date.getTime())) return '-'
  const pad = (part: number) => String(part).padStart(2, '0')
  return [
    date.getFullYear(),
    pad(date.getMonth() + 1),
    pad(date.getDate()),
  ].join('-') + ` ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

function portsText(environment: ServiceEnvironment) {
  if (!environment.ports.length) return '-'
  return environment.ports
    .map((port) => `${port.host_port}:${port.container_port}`)
    .join(', ')
}

function imageBuildInfo(environment: ServiceEnvironment) {
  return environmentStatus(environment)?.image_build ?? null
}

function sourceBranchLabel(environment: ServiceEnvironment) {
  return imageBuildInfo(environment)?.git_branch || '-'
}

function sourceCommitLabel(environment: ServiceEnvironment) {
  return imageBuildInfo(environment)?.commit_sha?.trim().slice(0, 8) || '-'
}

function sourceCommitMessage(environment: ServiceEnvironment) {
  return imageBuildInfo(environment)?.commit_info?.trim() || ''
}

function healthCheckLabel(environment: ServiceEnvironment) {
  if (!props.service?.health_check.enabled) return '跳过'
  const status = environmentStatus(environment)
  if (!status) return '未知'
  return status.running ? '通过' : '未通过'
}

function healthCheckPassed(environment: ServiceEnvironment) {
  return healthCheckLabel(environment) === '通过'
}

function canRestartEnvironment(environment: ServiceEnvironment) {
  const status = environmentStatus(environment)
  return Boolean(status?.exists)
}

function imageLabel(image?: string | null) {
  if (!image) return '-'
  const last = image.split('/').pop() || image
  const serviceName = props.service?.name?.trim()
  if (serviceName && last.startsWith(`${serviceName}-`)) {
    return last.slice(serviceName.length + 1)
  }
  return last
}

async function copyImageRepository() {
  if (!props.service?.image_repository) return
  try {
    await navigator.clipboard.writeText(props.service.image_repository)
    notify.success('镜像仓库已复制')
  } catch {
    notify.error('复制失败')
  }
}

async function copyValue(value: string, message: string) {
  if (!value || value === '-') return
  try {
    await navigator.clipboard.writeText(value)
    notify.success(message)
  } catch {
    notify.error('复制失败')
  }
}

function openDeployment(deployment: Deployment) {
  router.push({ name: 'deployment-detail', params: { deploymentId: deployment.id } })
}

function openBuild(build: ImageBuild) {
  router.push({ name: 'image-build-detail', params: { buildId: build.id } })
}
</script>

<template>
  <div class="overview-content" :aria-busy="initialLoading">
    <div class="overview-dashboard">
      <section class="environment-overview-grid">
        <article
          v-for="environment in overviewEnvironments"
          :key="environment.id"
          class="environment-overview-card"
        >
          <div class="environment-card-head">
            <div class="environment-card-title">
              <UiSkeleton
                v-if="isLoadingEnvironment(environment)"
                width="84px"
                height="24px"
              />
              <strong v-else>{{ environment.environment_name }}</strong>
              <span v-if="environment.remark" class="environment-remark">{{ environment.remark }}</span>
            </div>
            <div class="environment-status-meta">
              <UiSkeleton v-if="initialLoading" width="64px" height="24px" />
              <template v-else>
                <span v-if="sampledAtLabel(environment) !== '-'">
                  更新于 {{ sampledAtLabel(environment) }}
                </span>
                <ElTag
                  v-if="environmentStatus(environment)?.is_stale"
                  size="small"
                  type="warning"
                >
                  数据已过期
                </ElTag>
                <ElTag size="small" :type="statusType(displayStatus(environment))">
                  {{ displayStatus(environment) }}
                </ElTag>
              </template>
            </div>
          </div>
          <div class="environment-card-primary">
            <div class="environment-info-cell">
              <span>镜像版本</span>
              <div class="environment-copyable">
                <UiSkeleton v-if="initialLoading" width="108px" />
                <strong v-else class="mono truncate">{{ displayImage(environment) }}</strong>
                <ElButton
                  v-if="!initialLoading && displayImage(environment) !== '-'"
                  :icon="DocumentCopy"
                  class="compact-copy-button"
                  size="small"
                  text
                  aria-label="复制镜像版本"
                  @click="copyValue(displayImage(environment), '镜像版本已复制')"
                />
              </div>
            </div>
            <div class="environment-info-cell">
              <span>容器名</span>
              <div class="environment-copyable">
                <UiSkeleton v-if="isLoadingEnvironment(environment)" width="126px" />
                <strong v-else class="mono truncate">{{ environment.container_name }}</strong>
                <ElButton
                  v-if="!isLoadingEnvironment(environment)"
                  :icon="DocumentCopy"
                  class="compact-copy-button"
                  size="small"
                  text
                  aria-label="复制容器名"
                  @click="copyValue(environment.container_name, '容器名已复制')"
                />
              </div>
            </div>
            <div class="environment-info-cell">
              <span>部署时间</span>
              <UiSkeleton v-if="initialLoading" width="118px" />
              <strong v-else class="mono truncate">{{ lastDeployTime(environment) }}</strong>
            </div>
            <div class="environment-info-cell">
              <span>健康检查</span>
              <UiSkeleton v-if="initialLoading" width="54px" />
              <strong v-else class="environment-health" :class="{ 'is-ok': healthCheckPassed(environment) }">
                <el-icon>
                  <CircleCheck v-if="healthCheckPassed(environment)" />
                  <Warning v-else />
                </el-icon>
                {{ healthCheckLabel(environment) }}
              </strong>
            </div>
          </div>
          <div class="environment-card-metrics">
            <div class="environment-meter">
              <span>CPU 使用率</span>
              <UiSkeleton v-if="initialLoading" width="44px" height="16px" />
              <strong v-else>{{ formatCpuLimitPercent(cpuMeterPercent(environment)) }}</strong>
              <UiSkeleton v-if="initialLoading" width="108px" height="11px" />
              <em v-else>{{ formatCpuCores(cpuUsedCores(environment)) }} vCPU / {{ cpuLimitText(environment) }}</em>
              <div class="meter-line">
                <i :style="{ width: initialLoading ? '0%' : `${cpuMeterPercent(environment)}%` }" />
              </div>
            </div>
            <div class="environment-meter">
              <span>内存使用率</span>
              <UiSkeleton v-if="initialLoading" width="44px" height="16px" />
              <strong v-else>{{ Math.round(memoryPercent(environment)) }}%</strong>
              <UiSkeleton v-if="initialLoading" width="108px" height="11px" />
              <em v-else>{{ memoryText(environment) }}</em>
              <div class="meter-line">
                <i :style="{ width: initialLoading ? '0%' : `${memoryPercent(environment)}%` }" />
              </div>
            </div>
            <div class="environment-info-cell environment-port-cell">
              <span>端口</span>
              <UiSkeleton v-if="isLoadingEnvironment(environment)" width="82px" />
              <strong v-else class="mono truncate">{{ portsText(environment) }}</strong>
            </div>
            <div v-if="!initialLoading && imageBuildInfo(environment)" class="environment-info-cell environment-source-cell">
              <span>Source</span>
              <div class="environment-source-row">
                <GitBranch :size="14" />
                <strong class="environment-source-pill mono">{{ sourceBranchLabel(environment) }}</strong>
                <GitCommitHorizontal :size="14" />
                <strong class="environment-source-commit mono">{{ sourceCommitLabel(environment) }}</strong>
              </div>
              <div
                v-if="sourceCommitMessage(environment)"
                class="environment-source-message"
                :title="sourceCommitMessage(environment)"
              >
                {{ sourceCommitMessage(environment) }}
              </div>
            </div>
          </div>
          <div class="environment-card-actions">
            <ElButton
              link
              type="primary"
              size="small"
              class="environment-action-button"
              :disabled="initialLoading"
              @click="emit('view-logs', environment.environment_name)"
            >
              <el-icon><View /></el-icon>
              查看日志
            </ElButton>
            <ElButton
              link
              type="primary"
              size="small"
              class="environment-action-button"
              :disabled="initialLoading"
              @click="emit('view-deployments', environment.environment_name)"
            >
              <el-icon><Tickets /></el-icon>
              发布记录
            </ElButton>
            <ElButton
              v-if="!readOnly"
              link
              type="primary"
              size="small"
              class="environment-action-button"
              :loading="restarting"
              :disabled="initialLoading || !canRestartEnvironment(environment)"
              @click="emit('restart-environment', environment.environment_name)"
            >
              <el-icon><RefreshRight /></el-icon>
              重启
            </ElButton>
            <UiMenu v-if="!readOnly && !initialLoading">
              <template #trigger>
                <ElButton
                  size="small"
                  class="environment-more-button"
                >
                  更多操作
                  <el-icon><MoreFilled /></el-icon>
                </ElButton>
              </template>
              <UiMenuItem
                @select="emit('configure-environment', environment.environment_name)"
              >
                <el-icon><Document /></el-icon>
                环境配置
              </UiMenuItem>
              <UiMenuItem
                :disabled="!canRestartEnvironment(environment)"
                @select="emit('stop-environment', environment.environment_name)"
              >
                <el-icon><Warning /></el-icon>
                停止容器
              </UiMenuItem>
            </UiMenu>
            <ElButton
              v-else-if="!readOnly"
              size="small"
              class="environment-more-button"
              disabled
            >
              更多操作
              <el-icon><MoreFilled /></el-icon>
            </ElButton>
          </div>
        </article>
        <div v-if="!initialLoading && !environments.length" class="empty-state">暂无可用环境</div>
      </section>

      <aside class="overview-side-cards">
        <section class="compact-card">
          <div class="compact-card-head">
            <h3>
              <el-icon><InfoFilled /></el-icon>
              基础信息
            </h3>
          </div>
          <div class="compact-description">
            <div>
              <span>服务名称</span>
              <UiSkeleton v-if="initialLoading && !service" width="112px" />
              <strong v-else>{{ service?.name || '-' }}</strong>
            </div>
            <div>
              <span>镜像仓库</span>
              <div class="copyable-value">
                <UiSkeleton v-if="initialLoading && !service" width="184px" />
                <strong v-else class="mono wrap-text">{{ service?.image_repository || '-' }}</strong>
                <ElButton
                  v-if="service?.image_repository"
                  :icon="DocumentCopy"
                  class="compact-copy-button"
                  size="small"
                  text
                  aria-label="复制镜像仓库"
                  @click="copyImageRepository"
                />
              </div>
            </div>
            <div>
              <span>构建状态</span>
              <UiSkeleton v-if="initialLoading && !service" width="48px" />
              <strong v-else>{{ service?.build.enabled ? '已启用' : '未启用' }}</strong>
            </div>
            <div>
              <span>健康检查</span>
              <UiSkeleton v-if="initialLoading && !service" width="92px" />
              <strong v-else>{{ service?.health_check.enabled ? `${service.health_check.path} :${service.health_check.port}` : '跳过' }}</strong>
            </div>
          </div>
        </section>

        <section class="compact-card">
          <div class="compact-card-head">
            <h3>
              <el-icon><Upload /></el-icon>
              最近发布
            </h3>
            <ElButton
              link
              type="primary"
              size="small"
              class="compact-link-button"
              @click="emit('view-all-deployments')"
            >
              查看全部
              <el-icon><ArrowRight /></el-icon>
            </ElButton>
          </div>
          <div v-if="initialLoading" class="compact-table" aria-hidden="true">
            <div class="compact-table-row compact-table-head">
              <span>环境</span>
              <span>镜像</span>
              <span>状态</span>
            </div>
            <div v-for="row in 2" :key="row" class="compact-table-row">
              <UiSkeleton :width="row === 1 ? '52px' : '68px'" />
              <UiSkeleton :width="row === 1 ? '82%' : '68%'" />
              <UiSkeleton width="48px" height="22px" />
            </div>
          </div>
          <div v-else-if="latestDeployment" class="compact-table">
            <div class="compact-table-row compact-table-head">
              <span>环境</span>
              <span>镜像</span>
              <span>状态</span>
            </div>
            <div
              v-for="deployment in recentDeployments"
              :key="deployment.id"
              class="compact-table-row"
              role="button"
              tabindex="0"
              @click="openDeployment(deployment)"
              @keydown.enter="openDeployment(deployment)"
            >
              <strong>{{ deployment.environment_name }}</strong>
              <span class="mono truncate">{{ imageLabel(deployment.resolved_image || deployment.image_tag) }}</span>
              <ElTag size="small" :type="statusType(deployment.status)">{{ deployment.status }}</ElTag>
            </div>
          </div>
          <div v-else class="empty-state">暂无发布记录</div>
        </section>

        <section class="compact-card">
          <div class="compact-card-head">
            <h3>
              <el-icon><Clock /></el-icon>
              最近构建
            </h3>
            <ElButton
              link
              type="primary"
              size="small"
              class="compact-link-button"
              @click="emit('view-all-builds')"
            >
              查看全部
              <el-icon><ArrowRight /></el-icon>
            </ElButton>
          </div>
          <div v-if="initialLoading" class="compact-table" aria-hidden="true">
            <div class="compact-table-row compact-table-head">
              <span>镜像标签</span>
              <span>状态</span>
              <span>构建时间</span>
            </div>
            <div v-for="row in 2" :key="row" class="compact-table-row">
              <UiSkeleton :width="row === 1 ? '74%' : '62%'" />
              <UiSkeleton width="48px" height="22px" />
              <UiSkeleton width="88px" />
            </div>
          </div>
          <div v-else-if="latestBuild" class="compact-table">
            <div class="compact-table-row compact-table-head">
              <span>镜像标签</span>
              <span>状态</span>
              <span>构建时间</span>
            </div>
            <div
              v-for="build in recentBuilds"
              :key="build.id"
              class="compact-table-row"
              role="button"
              tabindex="0"
              @click="openBuild(build)"
              @keydown.enter="openBuild(build)"
            >
              <strong class="truncate">{{ build.image_tag }}</strong>
              <ElTag size="small" :type="statusType(build.status)">{{ build.status }}</ElTag>
              <span class="truncate">{{ build.created_at }}</span>
            </div>
          </div>
          <div v-else class="empty-state">暂无构建记录</div>
        </section>
      </aside>
    </div>
  </div>
</template>
