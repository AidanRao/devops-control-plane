<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  ElButton,
  ElDescriptions,
  ElDescriptionsItem,
  ElDialog,
  ElEmpty,
  ElInput,
  ElMessage,
  ElOption,
  ElPopconfirm,
  ElProgress,
  ElSelect,
  ElTable,
  ElTableColumn,
  ElTag,
} from 'element-plus'
import { ArrowLeft, Close, Delete, EditPen, Refresh, SwitchButton, Upload } from '@element-plus/icons-vue'
import { fetchAgents, type AgentInfo } from '@/api/agents'
import ServiceConfigDialog from '@/components/ServiceConfigDialog.vue'
import {
  createDeployment,
  createImageBuild,
  deleteServiceContainer,
  fetchContainerLogs,
  fetchContainerStatus,
  fetchDeployments,
  fetchImageBuildBranches,
  fetchImageBuilds,
  fetchProject,
  fetchService,
  restartServiceContainer,
  startServiceContainer,
  stopServiceContainer,
  updateService,
  type ContainerLogs,
  type ContainerStatus,
  type Deployment,
  type DockerService,
  type ImageBuild,
  type Project,
  type ServicePayload,
} from '@/api/deployments'

const props = defineProps<{ projectId: string; serviceId: string }>()
const router = useRouter()
const project = ref<Project | null>(null)
const service = ref<DockerService | null>(null)
const deployments = ref<Deployment[]>([])
const imageBuilds = ref<ImageBuild[]>([])
const imageBuildBranches = ref<string[]>([])
const agents = ref<AgentInfo[]>([])
const loading = ref(false)
const deploying = ref(false)
const buildingImage = ref(false)
const branchesLoading = ref(false)
const editDialogVisible = ref(false)
const savingService = ref(false)
const containerStatus = ref<ContainerStatus | null>(null)
const containerLogs = ref<ContainerLogs | null>(null)
const containerLoading = ref(false)
const logsLoading = ref(false)
const containerError = ref('')
const logsError = ref('')
const starting = ref(false)
const stopping = ref(false)
const restarting = ref(false)
const deleting = ref(false)
const deleteDialogVisible = ref(false)
const imageTag = ref('')
const buildBranch = ref('main')
const buildTag = ref('')
const activeRuntimeTab = ref<'logs' | 'stats' | 'history'>('logs')

const runtimeTabs = [
  { key: 'logs', label: '日志' },
  { key: 'stats', label: '资源统计' },
  { key: 'history', label: '发布历史' },
] as const

const resolvedPreview = computed(() => {
  if (!service.value || !imageTag.value.trim()) return ''
  return `${service.value.image_repository}:${imageTag.value.trim()}`
})

const buildImagePreview = computed(() => {
  if (!service.value || !buildTag.value.trim()) return ''
  return `${service.value.image_repository}:${buildTag.value.trim()}`
})

const runtimeImage = computed(() => containerStatus.value?.image || service.value?.image_repository || '-')

const runtimePorts = computed(() => {
  if (containerStatus.value?.ports.length) return containerStatus.value.ports.map(formatPort)
  return service.value?.ports ?? []
})

const runtimeStatusLabel = computed(() => {
  if (containerStatus.value) return containerStatus.value.exists ? containerStatus.value.status : 'NotFound'
  if (containerLoading.value) return 'Loading'
  if (containerError.value) return 'Unknown'
  return 'Unknown'
})

async function load() {
  loading.value = true
  try {
    const [projectData, serviceData, deploymentData, imageBuildData, agentData] = await Promise.all([
      fetchProject(props.projectId),
      fetchService(props.projectId, props.serviceId),
      fetchDeployments(props.projectId, props.serviceId),
      fetchImageBuilds(props.projectId, props.serviceId),
      fetchAgents(),
    ])
    project.value = projectData
    service.value = serviceData
    deployments.value = deploymentData
    imageBuilds.value = imageBuildData
    agents.value = agentData
    if (serviceData.build_enabled) {
      await loadImageBuildBranches(false)
    } else {
      imageBuildBranches.value = []
    }
    await refreshRuntime(false)
  } finally {
    loading.value = false
  }
}

function statusType(status: string): 'success' | 'warning' | 'danger' | 'info' {
  if (status === 'Succeeded') return 'success'
  if (status === 'Failed' || status === 'Rejected') return 'danger'
  if (status === 'Running' || status === 'Pending') return 'warning'
  return 'info'
}

function containerStatusType(status: ContainerStatus | null): 'success' | 'warning' | 'danger' | 'info' {
  if (!status || !status.exists) return 'info'
  if (status.running) return 'success'
  if (status.status === 'exited' || status.status === 'dead') return 'danger'
  return 'warning'
}

function percentValue(value?: number | null): number {
  if (value == null || Number.isNaN(value)) return 0
  return Math.min(Math.max(value, 0), 100)
}

function healthCheckLabel(item: DockerService): string {
  if (item.health_check_port <= 0) return '-'
  return `127.0.0.1:${item.health_check_port}${item.health_check_path || '/'}`
}

function formatPort(port: { private_port: string; type: string; public_address: string; public_port: string }) {
  const target = `${port.private_port}/${port.type || 'tcp'}`
  if (!port.public_port) return target
  return `${port.public_address || '0.0.0.0'}:${port.public_port} -> ${target}`
}

function actionError(e: any, fallback: string): string {
  return e?.response?.data?.detail || fallback
}

async function refreshContainerStatus(showMessage = true) {
  containerLoading.value = true
  try {
    containerStatus.value = await fetchContainerStatus(props.projectId, props.serviceId)
    containerError.value = ''
    if (showMessage) ElMessage.success('容器状态已刷新')
  } catch (e: any) {
    containerStatus.value = null
    containerError.value = actionError(e, '读取容器状态失败')
    if (showMessage) ElMessage.error(containerError.value)
  } finally {
    containerLoading.value = false
  }
}

async function refreshContainerLogs(showMessage = true) {
  logsLoading.value = true
  try {
    containerLogs.value = await fetchContainerLogs(props.projectId, props.serviceId)
    logsError.value = ''
    if (showMessage) ElMessage.success('容器日志已刷新')
  } catch (e: any) {
    containerLogs.value = null
    logsError.value = actionError(e, '读取容器日志失败')
    if (showMessage) ElMessage.error(logsError.value)
  } finally {
    logsLoading.value = false
  }
}

async function refreshRuntime(showMessage = true) {
  await Promise.all([
    refreshContainerStatus(false),
    refreshContainerLogs(false),
  ])
  if (showMessage && !containerError.value && !logsError.value) {
    ElMessage.success('容器状态与日志已刷新')
  }
}

async function stopContainer() {
  stopping.value = true
  try {
    await stopServiceContainer(props.projectId, props.serviceId)
    ElMessage.success('停止命令已执行')
    await refreshRuntime(false)
  } catch (e: any) {
    ElMessage.error(actionError(e, '停止容器失败'))
  } finally {
    stopping.value = false
  }
}

async function startContainer() {
  starting.value = true
  try {
    await startServiceContainer(props.projectId, props.serviceId)
    ElMessage.success('启动命令已执行')
    await refreshRuntime(false)
  } catch (e: any) {
    ElMessage.error(actionError(e, '启动容器失败'))
  } finally {
    starting.value = false
  }
}

async function restartContainer() {
  restarting.value = true
  try {
    await restartServiceContainer(props.projectId, props.serviceId)
    ElMessage.success('重启命令已执行')
    await refreshRuntime(false)
  } catch (e: any) {
    ElMessage.error(actionError(e, '重启容器失败'))
  } finally {
    restarting.value = false
  }
}

async function deleteContainer() {
  deleting.value = true
  try {
    await deleteServiceContainer(props.projectId, props.serviceId)
    ElMessage.success('删除命令已执行')
    await refreshRuntime(false)
  } catch (e: any) {
    ElMessage.error(actionError(e, '删除容器失败'))
  } finally {
    deleting.value = false
  }
}

async function submitDeployment() {
  const tag = imageTag.value.trim()
  if (!tag) {
    ElMessage.warning('镜像 tag 不能为空')
    return
  }
  if (tag.includes('/') || tag.includes(':')) {
    ElMessage.warning('只填写 tag，不填写完整镜像')
    return
  }
  deploying.value = true
  try {
    const deployment = await createDeployment(props.projectId, props.serviceId, tag)
    imageTag.value = ''
    await load()
    await router.push({ name: 'deployment-detail', params: { deploymentId: deployment.id } })
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '发布失败')
  } finally {
    deploying.value = false
  }
}

async function loadImageBuildBranches(showMessage = true) {
  branchesLoading.value = true
  try {
    imageBuildBranches.value = await fetchImageBuildBranches(props.projectId, props.serviceId)
    if (imageBuildBranches.value.length && !imageBuildBranches.value.includes(buildBranch.value)) {
      buildBranch.value = imageBuildBranches.value[0]
    }
    if (!imageBuildBranches.value.length) buildBranch.value = ''
    if (showMessage) ElMessage.success('分支列表已刷新')
  } catch (e: any) {
    imageBuildBranches.value = []
    if (showMessage) ElMessage.error(e?.response?.data?.detail || '读取分支列表失败')
  } finally {
    branchesLoading.value = false
  }
}

async function submitImageBuild() {
  if (!service.value?.build_enabled) {
    ElMessage.warning('当前服务未启用镜像构建')
    return
  }
  const branch = buildBranch.value.trim()
  const tag = buildTag.value.trim()
  if (!branch || !tag) {
    ElMessage.warning('分支和镜像 tag 不能为空')
    return
  }
  if (tag.includes('/') || tag.includes(':')) {
    ElMessage.warning('只填写 tag，不填写完整镜像')
    return
  }
  buildingImage.value = true
  try {
    const build = await createImageBuild(props.projectId, props.serviceId, branch, tag)
    buildTag.value = ''
    await load()
    await router.push({ name: 'image-build-detail', params: { buildId: build.id } })
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '构建失败')
  } finally {
    buildingImage.value = false
  }
}

function openEditDialog() {
  editDialogVisible.value = true
}

async function submitServiceUpdate(payload: ServicePayload) {
  savingService.value = true
  try {
    service.value = await updateService(props.projectId, props.serviceId, payload)
    editDialogVisible.value = false
    ElMessage.success('服务配置已保存')
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '保存服务配置失败')
  } finally {
    savingService.value = false
  }
}

function goBack() {
  router.push({ name: 'project-detail', params: { projectId: props.projectId } })
}

onMounted(load)
watch(() => [props.projectId, props.serviceId], load)
</script>

<template>
  <div class="service-detail">
    <header class="page-header">
      <button class="back-btn" @click="goBack">
        <ArrowLeft class="back-icon" />
        <span>返回</span>
      </button>
      <div class="title-block">
        <h1>{{ service?.name || '服务' }}</h1>
        <div class="subhead">{{ project?.name || '项目' }}</div>
      </div>
      <div class="header-actions">
        <el-button :icon="EditPen" :disabled="!service" @click="openEditDialog">编辑配置</el-button>
        <el-button :icon="Refresh" :loading="loading" @click="load">刷新</el-button>
      </div>
    </header>

    <main class="layout">
      <section class="panel">
        <div class="panel-title">服务配置</div>
        <el-descriptions v-if="service" :column="1" border size="small">
          <el-descriptions-item label="容器">{{ service.container_name }}</el-descriptions-item>
          <el-descriptions-item label="默认 Agent">{{ service.default_agent_id }}</el-descriptions-item>
          <el-descriptions-item label="镜像仓库">{{ service.image_repository }}</el-descriptions-item>
          <el-descriptions-item label="镜像构建">
            <el-tag size="small" :type="service.build_enabled ? 'success' : 'info'">
              {{ service.build_enabled ? '已启用' : '未启用' }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item v-if="service.build_enabled" label="构建 Agent">
            {{ service.build_agent_id || '-' }}
          </el-descriptions-item>
          <el-descriptions-item v-if="service.build_enabled" label="Git 仓库">
            {{ service.git_repository || '-' }}
          </el-descriptions-item>
          <el-descriptions-item v-if="service.build_enabled" label="构建目录">
            {{ service.build_context_dir || '.' }}
          </el-descriptions-item>
          <el-descriptions-item label="端口">
            <div v-if="service.ports.length" class="tag-list">
              <el-tag v-for="port in service.ports" :key="port" size="small">{{ port }}</el-tag>
            </div>
            <span v-else>-</span>
          </el-descriptions-item>
          <el-descriptions-item label="环境变量">
            <div v-if="Object.keys(service.env).length" class="kv-list">
              <div v-for="(value, key) in service.env" :key="key" class="kv-row">
                <span class="kv-key">{{ key }}</span>
                <span class="kv-value">{{ value }}</span>
              </div>
            </div>
            <span v-else>-</span>
          </el-descriptions-item>
          <el-descriptions-item label="卷挂载">
            <div v-if="service.volumes.length" class="stack-list">
              <code v-for="volume in service.volumes" :key="volume">{{ volume }}</code>
            </div>
            <span v-else>-</span>
          </el-descriptions-item>
          <el-descriptions-item label="网络">{{ service.network || '-' }}</el-descriptions-item>
          <el-descriptions-item label="重启策略">{{ service.restart_policy }}</el-descriptions-item>
          <el-descriptions-item label="健康检查">{{ healthCheckLabel(service) }}</el-descriptions-item>
        </el-descriptions>
      </section>

      <section class="panel publish-panel">
        <div class="panel-title">发布</div>
        <div class="publish-row">
          <el-input
            v-model="imageTag"
            placeholder="镜像 tag"
            :disabled="deploying"
            @keyup.enter="submitDeployment"
          />
          <el-button type="primary" :icon="Upload" :loading="deploying" @click="submitDeployment">
            发布
          </el-button>
        </div>
        <div class="resolved-image">{{ resolvedPreview || service?.image_repository || '-' }}</div>
      </section>

      <section class="panel build-panel">
        <div class="panel-title">镜像构建</div>
        <div v-if="service?.build_enabled" class="build-config-meta">
          <span>Agent {{ service.build_agent_id || '-' }}</span>
          <span class="mono">{{ service.git_repository || '-' }}</span>
          <span class="mono">{{ service.build_context_dir || '.' }}</span>
        </div>
        <div v-if="service?.build_enabled" class="build-row">
          <el-select
            v-model="buildBranch"
            filterable
            default-first-option
            placeholder="Git 分支"
            :loading="branchesLoading"
            :disabled="buildingImage"
          >
            <el-option
              v-for="branch in imageBuildBranches"
              :key="branch"
              :label="branch"
              :value="branch"
            />
          </el-select>
          <el-input
            v-model="buildTag"
            placeholder="镜像 tag"
            :disabled="buildingImage"
            @keyup.enter="submitImageBuild"
          />
          <el-button :icon="Refresh" :loading="branchesLoading" :disabled="buildingImage" @click="loadImageBuildBranches()">
            刷新分支
          </el-button>
          <el-button type="primary" :icon="Upload" :loading="buildingImage" @click="submitImageBuild">
            构建并推送
          </el-button>
        </div>
        <div v-if="service?.build_enabled" class="resolved-image">
          {{ buildImagePreview || service?.image_repository || '-' }}
        </div>
        <el-empty v-else description="未启用镜像构建" :image-size="60" />
        <el-table v-if="imageBuilds.length" :data="imageBuilds" size="small" class="build-table">
          <el-table-column prop="git_branch" label="分支" min-width="120" />
          <el-table-column prop="image_tag" label="Tag" min-width="120" />
          <el-table-column prop="resolved_image" label="镜像" min-width="220" show-overflow-tooltip />
          <el-table-column prop="agent_id" label="Agent" min-width="130" show-overflow-tooltip />
          <el-table-column label="状态" width="110">
            <template #default="{ row }: { row: ImageBuild }">
              <el-tag size="small" :type="statusType(row.status)">{{ row.status }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="90">
            <template #default="{ row }: { row: ImageBuild }">
              <router-link
                class="name-link"
                :to="{ name: 'image-build-detail', params: { buildId: row.id } }"
              >
                查看
              </router-link>
            </template>
          </el-table-column>
        </el-table>
      </section>

      <section class="panel runtime-panel">
        <div class="runtime-hero">
          <div class="runtime-identity">
            <div class="panel-title">运行状态</div>
            <h2>{{ service?.name || '服务' }}</h2>
            <div class="runtime-meta">
              <span>容器 {{ service?.container_name || '-' }}</span>
              <span class="mono">{{ runtimeImage }}</span>
              <span v-if="runtimePorts.length" class="runtime-port mono">{{ runtimePorts[0] }}</span>
              <span>Agent {{ service?.default_agent_id || '-' }}</span>
            </div>
          </div>

          <div class="runtime-control">
            <div class="runtime-status">
              <span class="runtime-status-label">STATUS</span>
              <el-tag :type="containerStatusType(containerStatus)" size="small">
                {{ runtimeStatusLabel }}
              </el-tag>
            </div>
            <div class="runtime-actions">
              <el-button :icon="Refresh" :loading="containerLoading || logsLoading" @click="refreshRuntime()">
                刷新
              </el-button>
              <template v-if="containerStatus?.running">
                <el-popconfirm
                  title="确认停止这个容器？"
                  confirm-button-text="停止"
                  cancel-button-text="取消"
                  @confirm="stopContainer"
                >
                  <template #reference>
                    <el-button
                      type="danger"
                      plain
                      :icon="Close"
                      :loading="stopping"
                      :disabled="!containerStatus?.exists"
                    >
                      停止
                    </el-button>
                  </template>
                </el-popconfirm>
              </template>
              <el-button
                v-else
                type="success"
                plain
                :icon="SwitchButton"
                :loading="starting"
                :disabled="!containerStatus?.exists"
                @click="startContainer"
              >
                启动
              </el-button>
              <el-button
                type="primary"
                plain
                :icon="SwitchButton"
                :loading="restarting"
                :disabled="!containerStatus?.exists"
                @click="restartContainer"
              >
                重启
              </el-button>
              <el-button
                type="danger"
                :icon="Delete"
                :disabled="!containerStatus?.exists"
                @click="deleteDialogVisible = true"
              >
                删除
              </el-button>
            </div>
          </div>
        </div>

        <el-dialog
          v-model="deleteDialogVisible"
          title="确认删除"
          width="400px"
          center
          :close-on-click-modal="false"
        >
          <div style="text-align: center; padding: 16px 0;">
            <p style="margin: 0; font-size: 16px;">是否确定删除容器，这可能会导致服务中断</p>
          </div>
          <template #footer>
            <el-button @click="deleteDialogVisible = false">取消</el-button>
            <el-button type="danger" :loading="deleting" @click="deleteContainer">确认</el-button>
          </template>
        </el-dialog>

        <div class="runtime-tabs" role="tablist" aria-label="运行状态分区">
          <button
            v-for="tab in runtimeTabs"
            :key="tab.key"
            type="button"
            class="runtime-tab"
            :class="{ active: activeRuntimeTab === tab.key }"
            role="tab"
            :aria-selected="activeRuntimeTab === tab.key"
            @click="activeRuntimeTab = tab.key"
          >
            {{ tab.label }}
          </button>
        </div>

        <div class="runtime-tab-body">
          <div v-if="activeRuntimeTab === 'logs'" class="logs-section">
            <div v-if="logsError" class="logs-error">{{ logsError }}</div>
            <pre v-else v-loading="logsLoading" class="log-output">{{ containerLogs?.logs || '暂无日志' }}</pre>
          </div>

          <div v-else-if="activeRuntimeTab === 'stats'" class="runtime-stats" v-loading="containerLoading">
            <div v-if="containerError" class="runtime-error">{{ containerError }}</div>
            <el-empty
              v-else-if="!containerStatus"
              description="暂无容器状态"
              :image-size="72"
            />
            <div v-else class="stats-layout">
              <div class="stats-column">
                <div class="section-title">资源统计</div>
                <div class="resource-item">
                  <div class="resource-head">
                    <span>CPU</span>
                    <strong>{{ containerStatus.resources?.cpu_percent ?? '-' }}%</strong>
                  </div>
                  <el-progress
                    :percentage="percentValue(containerStatus.resources?.cpu_percent)"
                    :show-text="false"
                  />
                </div>
                <div class="resource-item">
                  <div class="resource-head">
                    <span>内存</span>
                    <strong>
                      {{ containerStatus.resources?.memory_usage || '-' }}
                      <template v-if="containerStatus.resources?.memory_limit">
                        / {{ containerStatus.resources.memory_limit }}
                      </template>
                    </strong>
                  </div>
                  <el-progress
                    :percentage="percentValue(containerStatus.resources?.memory_percent)"
                    :show-text="false"
                  />
                </div>
                <div class="status-list">
                  <div class="status-line">
                    <span>启动时间</span>
                    <strong class="mono">{{ containerStatus.started_at || '-' }}</strong>
                  </div>
                  <div class="status-line">
                    <span>重启次数</span>
                    <strong>{{ containerStatus.restart_count }}</strong>
                  </div>
                  <div class="status-line">
                    <span>结束时间</span>
                    <strong class="mono">{{ containerStatus.finished_at || '-' }}</strong>
                  </div>
                </div>
              </div>

              <div class="stats-column runtime-facts">
                <div class="section-title">端口与环境变量</div>
                <div class="runtime-section">
                  <div class="subsection-title">端口</div>
                  <div v-if="runtimePorts.length" class="stack-list">
                    <code v-for="port in runtimePorts" :key="port">{{ port }}</code>
                  </div>
                  <span v-else class="empty-text">-</span>
                </div>

                <div class="runtime-section">
                  <div class="subsection-title">环境变量</div>
                  <div v-if="Object.keys(containerStatus.env).length" class="kv-list runtime-env">
                    <div v-for="(value, key) in containerStatus.env" :key="key" class="kv-row">
                      <span class="kv-key">{{ key }}</span>
                      <span class="kv-value">{{ value }}</span>
                    </div>
                  </div>
                  <span v-else class="empty-text">-</span>
                </div>
              </div>
            </div>
          </div>

          <div v-else class="history-tab">
            <el-table :data="deployments" v-loading="loading" size="small" stripe border empty-text=" ">
              <template #empty>
                <el-empty description="暂无部署记录" :image-size="72" />
              </template>
              <el-table-column label="状态" width="110">
                <template #default="{ row }: { row: Deployment }">
                  <el-tag size="small" :type="statusType(row.status)">{{ row.status }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="image_tag" label="Tag" min-width="140" show-overflow-tooltip />
              <el-table-column prop="resolved_image" label="镜像" min-width="260" show-overflow-tooltip />
              <el-table-column prop="target_agent_id" label="Agent" min-width="180" show-overflow-tooltip />
              <el-table-column label="操作" width="90">
                <template #default="{ row }: { row: Deployment }">
                  <router-link
                    class="name-link"
                    :to="{ name: 'deployment-detail', params: { deploymentId: row.id } }"
                  >
                    查看
                  </router-link>
                </template>
              </el-table-column>
            </el-table>
          </div>
        </div>
      </section>
    </main>

    <ServiceConfigDialog
      v-model:visible="editDialogVisible"
      title="编辑服务配置"
      submit-text="保存"
      :saving="savingService"
      :agents="agents"
      :service="service"
      @submit="submitServiceUpdate"
    />
  </div>
</template>

<style scoped>
.service-detail {
  min-height: 100%;
  padding: 24px;
  box-sizing: border-box;
}
.page-header {
  display: grid;
  grid-template-columns: auto 1fr auto;
  align-items: center;
  gap: 16px;
  margin-bottom: 18px;
}
.back-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 12px 7px 9px;
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 999px;
  color: #334155;
  cursor: pointer;
}
.back-icon {
  width: 16px;
  height: 16px;
}
.title-block {
  min-width: 0;
}
h1 {
  margin: 0;
  font-size: 22px;
  color: #0f172a;
}
.subhead {
  margin-top: 4px;
  font-size: 13px;
  color: #64748b;
}
.header-actions {
  display: flex;
  gap: 8px;
  justify-content: flex-end;
}
.layout {
  display: grid;
  grid-template-columns: minmax(280px, 380px) 1fr;
  gap: 16px;
}
.panel {
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  padding: 14px;
  min-width: 0;
}
.panel-title {
  font-size: 13px;
  color: #64748b;
  margin-bottom: 10px;
}
.publish-panel {
  align-self: start;
}
.build-panel {
  align-self: start;
}
.publish-row {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 8px;
}
.build-row {
  display: grid;
  grid-template-columns: minmax(150px, 0.9fr) minmax(120px, 0.8fr) auto auto;
  gap: 8px;
}
.build-config-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 14px;
  margin-bottom: 10px;
  color: #64748b;
  font-size: 12px;
}
.build-config-meta span {
  min-width: 0;
  overflow-wrap: anywhere;
}
.build-table {
  margin-top: 12px;
}
.resolved-image {
  margin-top: 8px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
  color: #64748b;
  overflow-wrap: anywhere;
}
.runtime-panel {
  grid-column: 1 / -1;
  padding: 0;
  overflow: hidden;
}
.runtime-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
}
.runtime-hero {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 16px;
  align-items: center;
  padding: 18px 20px 16px;
  border-bottom: 1px solid #e5e7eb;
}
.runtime-identity {
  min-width: 0;
}
.runtime-identity .panel-title {
  margin-bottom: 6px;
}
.runtime-identity h2 {
  margin: 0;
  color: #0f172a;
  font-size: 24px;
  line-height: 1.2;
}
.runtime-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 10px 16px;
  margin-top: 10px;
  color: #64748b;
  font-size: 13px;
}
.runtime-meta span {
  min-width: 0;
  overflow-wrap: anywhere;
}
.runtime-port {
  color: #2563eb;
  text-decoration: underline;
}
.runtime-control {
  display: flex;
  align-items: center;
  gap: 18px;
}
.runtime-status {
  min-width: 104px;
}
.runtime-status-label,
.section-title,
.subsection-title {
  display: block;
  margin-bottom: 7px;
  font-size: 12px;
  color: #64748b;
}
.runtime-status-label {
  color: #0f172a;
  font-weight: 700;
}
.runtime-tabs {
  display: flex;
  gap: 28px;
  padding: 0 20px;
  border-bottom: 1px solid #e5e7eb;
  overflow-x: auto;
}
.runtime-tab {
  appearance: none;
  flex: 0 0 auto;
  padding: 14px 0 11px;
  border: 0;
  border-bottom: 4px solid transparent;
  background: transparent;
  color: #1f2937;
  font: inherit;
  font-size: 15px;
  cursor: pointer;
}
.runtime-tab.active {
  border-bottom-color: #2563eb;
  color: #0f172a;
  font-weight: 700;
}
.runtime-tab-body {
  min-height: 260px;
  padding: 16px 20px 20px;
}
.runtime-error {
  padding: 10px 12px;
  border: 1px solid #fecaca;
  border-radius: 6px;
  background: #fef2f2;
  color: #b91c1c;
  font-size: 13px;
}
.mono {
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
}
.stats-layout {
  display: grid;
  grid-template-columns: minmax(260px, 0.9fr) minmax(320px, 1.1fr);
  gap: 16px;
}
.stats-column {
  min-width: 0;
  padding: 14px;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #fbfdff;
}
.resource-item,
.runtime-section {
  min-width: 0;
}
.resource-item {
  padding: 12px;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #ffffff;
}
.resource-item + .resource-item,
.resource-item + .status-list {
  margin-top: 12px;
}
.resource-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 8px;
  color: #334155;
  font-size: 13px;
}
.resource-head strong {
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
  font-weight: 600;
  color: #0f172a;
  text-align: right;
  overflow-wrap: anywhere;
}
.status-list {
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #ffffff;
  overflow: hidden;
}
.status-line {
  display: grid;
  grid-template-columns: 90px minmax(0, 1fr);
  gap: 10px;
  padding: 10px 12px;
  border-bottom: 1px solid #e5e7eb;
  align-items: center;
  font-size: 13px;
}
.status-line:last-child {
  border-bottom: 0;
}
.status-line span {
  color: #64748b;
}
.status-line strong {
  min-width: 0;
  color: #0f172a;
  font-weight: 600;
  overflow-wrap: anywhere;
}
.runtime-facts {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.runtime-env {
  max-height: 260px;
  overflow: auto;
  padding-right: 4px;
}
.empty-text {
  color: #94a3b8;
}
.logs-section {
  min-width: 0;
}
.logs-error {
  padding: 10px 12px;
  border: 1px solid #fecaca;
  border-radius: 6px;
  background: #fef2f2;
  color: #b91c1c;
  font-size: 13px;
}
.log-output {
  min-height: 340px;
  max-height: 540px;
  margin: 0;
  padding: 14px;
  overflow: auto;
  border-radius: 8px;
  background: #111827;
  color: #d1d5db;
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
  line-height: 1.55;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.name-link {
  color: #2563eb;
  font-weight: 600;
  text-decoration: none;
}
.name-link:hover {
  text-decoration: underline;
}
.tag-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.kv-list,
.stack-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.kv-row {
  display: grid;
  grid-template-columns: minmax(80px, 0.42fr) minmax(0, 1fr);
  gap: 8px;
  align-items: center;
  min-width: 0;
}
.kv-key,
.kv-value,
.stack-list code {
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
}
.kv-key {
  color: #475569;
  overflow: hidden;
  text-overflow: ellipsis;
}
.kv-value,
.stack-list code {
  color: #0f172a;
  overflow-wrap: anywhere;
}
.stack-list code {
  display: block;
  padding: 4px 6px;
  border-radius: 6px;
  background: #f8fafc;
}
@media (max-width: 860px) {
  .page-header,
  .layout,
  .runtime-hero,
  .stats-layout,
  .build-row {
    grid-template-columns: 1fr;
  }
  .runtime-control {
    align-items: flex-start;
    flex-direction: column;
  }
  .runtime-actions {
    justify-content: flex-start;
  }
  .runtime-tabs {
    gap: 20px;
  }
  .log-output {
    min-height: 240px;
  }
}
</style>
