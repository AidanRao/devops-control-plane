<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElButton, ElDialog, ElInput, ElMessage, ElOption, ElSelect, ElTabPane, ElTabs } from 'element-plus'
import {
  fetchContainerLogs,
  fetchContainerResourceHistory,
  fetchContainerStatus,
  fetchService,
  deleteServiceEnvironment,
  enableServiceEnvironment,
  restartServiceContainer,
  stopServiceContainer,
  updateService,
  updateServiceEnvironment,
  type ContainerLogs,
  type ContainerResourceHistory,
  type ContainerStatus,
  type DockerService,
  type ServiceEnvironment,
} from '@/entities/service'
import { createDeployment, fetchDeployments, type Deployment } from '@/entities/deployment'
import {
  createImageBuild,
  fetchImageBuildBranches,
  fetchImageBuilds,
  type ImageBuildBranch,
  type ImageBuild,
} from '@/entities/image-build'
import {
  createProjectEnvironment,
  fetchProject,
  fetchProjectEnvironments,
  type Project,
  type ProjectEnvironment,
} from '@/entities/project'
import { fetchProjectNetworks, type ProjectNetwork } from '@/entities/project-network'
import { fetchAgents, type AgentInfo } from '@/entities/agent'
import ServiceHeader from '@/widgets/service-detail/ui/ServiceHeader.vue'
import BuildsTab from '@/widgets/service-detail/ui/tabs/BuildsTab.vue'
import ConfigTab from '@/widgets/service-detail/ui/tabs/ConfigTab.vue'
import DeployTab from '@/widgets/service-detail/ui/tabs/DeployTab.vue'
import OverviewTab from '@/widgets/service-detail/ui/tabs/OverviewTab.vue'
import RuntimeTab from '@/widgets/service-detail/ui/tabs/RuntimeTab.vue'
import '@/widgets/service-detail/styles/serviceDetail.css'
import {
  applyServiceConfigForm,
  createEnvRow,
  createPortRow,
  createServiceConfigForm,
  createVolumeRow,
  serviceConfigFormToEnvironmentPayload,
  serviceConfigFormToPayload,
} from '@/features/services/config/model/serviceConfigForm'
import { resolveBuildBranch } from '@/features/services/create/model/serviceCreateWizard'

const props = defineProps<{ projectId: string; serviceId: string }>()
const router = useRouter()
const route = useRoute()
const IMAGE_BUILD_PAGE_SIZE = 10

const validTabs = ['overview', 'deploy', 'builds', 'runtime', 'config']
const activeTab = computed({
  get: () => (validTabs.includes(route.query.tab as string) ? (route.query.tab as string) : 'overview'),
  set: (value: string) => {
    router.replace({ query: { ...route.query, tab: value } })
  },
})

const project = ref<Project | null>(null)
const projectEnvironments = ref<ProjectEnvironment[]>([])
const service = ref<DockerService | null>(null)
const deployments = ref<Deployment[]>([])
const imageBuilds = ref<ImageBuild[]>([])
const imageBuildPage = ref(1)
const imageBuildTotal = ref(0)
const imageBuildBranches = ref<ImageBuildBranch[]>([])
const agents = ref<AgentInfo[]>([])
const networks = ref<ProjectNetwork[]>([])
const loading = ref(false)
const deploying = ref(false)
const buildingImage = ref(false)
const branchesLoading = ref(false)
const savingService = ref(false)
const containerStatus = ref<ContainerStatus | null>(null)
const environmentStatuses = ref<Record<string, ContainerStatus | null>>({})
const containerResourceHistory = ref<ContainerResourceHistory | null>(null)
const containerLogs = ref<ContainerLogs | null>(null)
const containerLoading = ref(false)
const resourceHistoryLoading = ref(false)
const logsLoading = ref(false)
const containerError = ref('')
const resourceHistoryError = ref('')
const logsError = ref('')
const stopping = ref(false)
const restarting = ref(false)
const deleteDialogVisible = ref(false)
const imageTag = ref('')
const deployEnvironmentName = ref('')
const buildBranch = ref('main')
const buildTag = ref('')
const buildTagMode = ref<'Auto' | 'Manual'>('Auto')
const editingSection = ref('') // 当前正在编辑的区块名称，空字符串表示未编辑

const configForm = reactive(createServiceConfigForm())
const environmentScopedSections = new Set(['environment-basic', 'network', 'runtime', 'ports', 'env', 'volumes'])

const enabledServiceEnvironments = computed(() => service.value?.environments.filter((item) => item.enabled) ?? [])

const selectedEnvironmentName = computed({
  get: () => {
    const requested = typeof route.query.env === 'string' ? route.query.env : ''
    if (requested && enabledServiceEnvironments.value.some((item) => item.environment_name === requested)) {
      return requested
    }
    return service.value?.default_environment_name || enabledServiceEnvironments.value[0]?.environment_name || 'dev'
  },
  set: (value: string) => {
    router.replace({ query: { ...route.query, env: value || undefined } })
  },
})

const selectedServiceEnvironment = computed<ServiceEnvironment | null>(() => {
  return enabledServiceEnvironments.value.find((item) => item.environment_name === selectedEnvironmentName.value) ?? null
})

const environmentNetworks = computed(() => {
  return networks.value.filter((network) => network.environment_name === selectedEnvironmentName.value)
})

const runtimeServiceView = computed<DockerService | null>(() => {
  if (!service.value) return null
  const environment = selectedServiceEnvironment.value
  if (!environment) return service.value
  return {
    ...service.value,
    default_agent_id: environment.agent_id,
    container_name: environment.container_base_name,
    ports: environment.ports,
    env: environment.env,
    volumes: environment.volumes,
    network_ids: environment.network_ids,
    networks: environment.networks,
    memory_limit_mb: environment.memory_limit_mb,
    cpu_limit: environment.cpu_limit,
    restart_policy: environment.restart_policy,
  }
})

function firstAgentId() {
  return agents.value[0]?.device_id ?? ''
}

function startEditSection(section: string) {
  const source = environmentScopedSections.has(section) ? runtimeServiceView.value : service.value
  applyServiceConfigForm(configForm, source, firstAgentId())
  editingSection.value = section
}

function cancelEditSection() {
  editingSection.value = ''
}

function addPort() {
  configForm.ports.push(createPortRow())
}

function removePort(id: number) {
  configForm.ports = configForm.ports.filter((row) => row.id !== id)
}

function addEnv() {
  configForm.env.push(createEnvRow())
}

function removeEnv(id: number) {
  configForm.env = configForm.env.filter((row) => row.id !== id)
}

function addVolume() {
  configForm.volumes.push(createVolumeRow())
}

function removeVolume(id: number) {
  configForm.volumes = configForm.volumes.filter((row) => row.id !== id)
}

async function submitConfigUpdate() {
  try {
    savingService.value = true
    if (environmentScopedSections.has(editingSection.value)) {
      const environmentPayload = serviceConfigFormToEnvironmentPayload(configForm)
      await updateServiceEnvironment(
        props.projectId,
        props.serviceId,
        selectedEnvironmentName.value,
        environmentPayload,
      )
      if (editingSection.value === 'runtime' && service.value) {
        const commonPayload = serviceConfigFormToPayload(configForm)
        service.value = await updateService(props.projectId, props.serviceId, {
          ...commonPayload,
          default_agent_id: service.value.default_agent_id,
          container_name: service.value.container_name,
          ports: service.value.ports,
          env: service.value.env,
          volumes: service.value.volumes,
          network_ids: service.value.network_ids,
          memory_limit_mb: service.value.memory_limit_mb,
          cpu_limit: service.value.cpu_limit,
          restart_policy: service.value.restart_policy,
        })
      } else {
        service.value = await fetchService(props.projectId, props.serviceId)
      }
    } else {
      const payload = serviceConfigFormToPayload(configForm)
      service.value = await updateService(props.projectId, props.serviceId, payload)
    }
    editingSection.value = ''
    ElMessage.success('服务配置已保存')
  } catch (error: any) {
    if (error instanceof Error && !(error as { response?: unknown }).response) {
      ElMessage.warning(error.message)
    } else {
      ElMessage.error(error?.response?.data?.detail || '保存服务配置失败')
    }
  } finally {
    savingService.value = false
  }
}

const runtimeStatusLabel = computed(() => {
  if (containerStatus.value) return containerStatus.value.exists ? containerStatus.value.status : 'Not Found'
  if (containerLoading.value) return 'Loading'
  if (containerError.value) return 'Unknown'
  return 'Unknown'
})

const runtimeStatusDesc = computed(() => {
  if (!containerStatus.value || !containerStatus.value.exists) return '服务未就绪：未找到运行中的容器'
  if (containerStatus.value.running) return '服务运行正常'
  return '服务异常：容器已停止'
})

const canRestart = computed(() => containerStatus.value?.exists === true)
const canStop = computed(() => containerStatus.value?.running === true)

async function load() {
  loading.value = true
  try {
    const [projectData, environmentData, serviceData, imageBuildData, agentData, networkData] = await Promise.all([
      fetchProject(props.projectId),
      fetchProjectEnvironments(props.projectId),
      fetchService(props.projectId, props.serviceId),
      fetchImageBuilds(props.projectId, props.serviceId, imageBuildPage.value, IMAGE_BUILD_PAGE_SIZE),
      fetchAgents(),
      fetchProjectNetworks(props.projectId),
    ])
    project.value = projectData
    projectEnvironments.value = environmentData
    service.value = serviceData
    deployEnvironmentName.value = selectedEnvironmentName.value
    buildBranch.value = serviceData.default_git_branch || 'main'
    deployments.value = await fetchDeployments(props.projectId, props.serviceId)
    imageBuilds.value = imageBuildData.items
    imageBuildPage.value = imageBuildData.page
    imageBuildTotal.value = imageBuildData.total
    agents.value = agentData
    networks.value = networkData

    let branchesTask: Promise<void>
    if (serviceData.build_enabled) {
      branchesTask = loadImageBuildBranches(false)
    } else {
      imageBuildBranches.value = []
      branchesTask = Promise.resolve()
    }

    await Promise.all([
      branchesTask,
      refreshAllEnvironmentStatuses(),
      refreshRuntime(false),
    ])
  } finally {
    loading.value = false
  }
}

async function loadImageBuilds(page = imageBuildPage.value) {
  const imageBuildData = await fetchImageBuilds(props.projectId, props.serviceId, page, IMAGE_BUILD_PAGE_SIZE)
  imageBuilds.value = imageBuildData.items
  imageBuildPage.value = imageBuildData.page
  imageBuildTotal.value = imageBuildData.total
}

async function refreshEnvironmentData(showMessage = false) {
  if (!service.value) return
  deployEnvironmentName.value = selectedEnvironmentName.value
  await refreshRuntime(showMessage)
}

async function refreshAllEnvironmentStatuses() {
  if (!service.value) return
  const entries = await Promise.all(
    enabledServiceEnvironments.value.map(async (environment) => {
      try {
        const status = await fetchContainerStatus(props.projectId, props.serviceId, environment.environment_name)
        return [environment.environment_name, status] as const
      } catch {
        return [environment.environment_name, null] as const
      }
    }),
  )
  environmentStatuses.value = Object.fromEntries(entries)
}

async function refreshContainerStatus(showMessage = true) {
  containerLoading.value = true
  try {
    containerStatus.value = await fetchContainerStatus(props.projectId, props.serviceId, selectedEnvironmentName.value)
    containerError.value = ''
    if (showMessage) ElMessage.success('容器状态已刷新')
  } catch (e: any) {
    containerStatus.value = null
    containerError.value = e?.response?.data?.detail || '读取容器状态失败'
    if (showMessage) ElMessage.error(containerError.value)
  } finally {
    containerLoading.value = false
  }
}

async function refreshContainerResourceHistory(showMessage = true) {
  resourceHistoryLoading.value = true
  try {
    containerResourceHistory.value = await fetchContainerResourceHistory(
      props.projectId,
      props.serviceId,
      selectedEnvironmentName.value,
    )
    resourceHistoryError.value = ''
    if (showMessage) ElMessage.success('资源历史已刷新')
  } catch (e: any) {
    containerResourceHistory.value = null
    resourceHistoryError.value = e?.response?.data?.detail || '读取资源历史失败'
    if (showMessage) ElMessage.error(resourceHistoryError.value)
  } finally {
    resourceHistoryLoading.value = false
  }
}

async function refreshContainerLogs(showMessage = true) {
  logsLoading.value = true
  try {
    containerLogs.value = await fetchContainerLogs(props.projectId, props.serviceId, selectedEnvironmentName.value)
    logsError.value = ''
    if (showMessage) ElMessage.success('容器日志已刷新')
  } catch (e: any) {
    containerLogs.value = null
    logsError.value = e?.response?.data?.detail || '读取容器日志失败'
    if (showMessage) ElMessage.error(logsError.value)
  } finally {
    logsLoading.value = false
  }
}

async function refreshRuntime(showMessage = true) {
  await Promise.all([
    refreshContainerStatus(false),
    refreshContainerResourceHistory(false),
    refreshContainerLogs(false),
  ])
  if (showMessage && !containerError.value && !resourceHistoryError.value && !logsError.value) {
    ElMessage.success('容器运行信息已刷新')
  }
}

async function stopContainer(environmentName = selectedEnvironmentName.value) {
  selectedEnvironmentName.value = environmentName
  stopping.value = true
  try {
    await stopServiceContainer(props.projectId, props.serviceId, environmentName)
    ElMessage.success('停止命令已执行')
    await refreshRuntime(false)
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '停止容器失败')
  } finally {
    stopping.value = false
  }
}

async function restartContainer(environmentName = selectedEnvironmentName.value) {
  selectedEnvironmentName.value = environmentName
  restarting.value = true
  try {
    await restartServiceContainer(props.projectId, props.serviceId, environmentName)
    ElMessage.success('重启命令已执行')
    await refreshRuntime(false)
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '重启容器失败')
  } finally {
    restarting.value = false
  }
}

function openEnvironmentLogs(environmentName: string) {
  selectedEnvironmentName.value = environmentName
  activeTab.value = 'runtime'
}

function openEnvironmentDeployments(environmentName: string) {
  deployEnvironmentName.value = environmentName
  selectedEnvironmentName.value = environmentName
  activeTab.value = 'deploy'
}

function openEnvironmentConfig(environmentName: string) {
  selectedEnvironmentName.value = environmentName
  activeTab.value = 'config'
}

async function enableEnvironment(environmentName: string) {
  try {
    await enableServiceEnvironment(props.projectId, props.serviceId, environmentName)
    service.value = await fetchService(props.projectId, props.serviceId)
    selectedEnvironmentName.value = environmentName
    deployEnvironmentName.value = environmentName
    ElMessage.success('服务环境已启用')
    await refreshAllEnvironmentStatuses()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '启用服务环境失败')
  }
}

async function createEnvironment(environmentName: string) {
  try {
    await createProjectEnvironment(props.projectId, { name: environmentName })
    projectEnvironments.value = await fetchProjectEnvironments(props.projectId)
    networks.value = await fetchProjectNetworks(props.projectId)
    await enableEnvironment(environmentName)
    ElMessage.success('项目环境已添加')
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '添加项目环境失败')
  }
}

async function deleteEnvironment() {
  try {
    const environmentName = selectedEnvironmentName.value
    await deleteServiceEnvironment(props.projectId, props.serviceId, environmentName)
    service.value = await fetchService(props.projectId, props.serviceId)
    selectedEnvironmentName.value = service.value.default_environment_name || enabledServiceEnvironments.value[0]?.environment_name || 'dev'
    deployEnvironmentName.value = selectedEnvironmentName.value
    ElMessage.success('服务环境已删除')
    await refreshAllEnvironmentStatuses()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '删除服务环境失败')
  }
}

async function submitDeployment() {
  const environmentName = deployEnvironmentName.value.trim()
  if (!environmentName) {
    ElMessage.warning('请选择发布环境')
    return
  }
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
    const deployment = await createDeployment(props.projectId, props.serviceId, environmentName, tag)
    selectedEnvironmentName.value = environmentName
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
    buildBranch.value = resolveBuildBranch(
      imageBuildBranches.value,
      service.value?.default_git_branch || buildBranch.value,
    )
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
  const tagMode = buildTagMode.value
  const selectedBranch = imageBuildBranches.value.find((item) => item.name === branch)
  const commitSha = selectedBranch?.commit_sha || ''
  if (!branch) {
    ElMessage.warning('请选择构建分支')
    return
  }
  if (tagMode === 'Auto' && !commitSha) {
    ElMessage.warning('自动生成 tag 需要先刷新分支 commit')
    return
  }
  if (tagMode === 'Manual' && !tag) {
    ElMessage.warning('镜像 tag 不能为空')
    return
  }
  if (tagMode === 'Manual' && (tag.includes('/') || tag.includes(':'))) {
    ElMessage.warning('只填写 tag，不填写完整镜像')
    return
  }
  buildingImage.value = true
  try {
    const build = await createImageBuild(
      props.projectId,
      props.serviceId,
      branch,
      tagMode === 'Manual' ? tag : '',
      tagMode,
      tagMode === 'Auto' ? commitSha : '',
    )
    buildTag.value = ''
    imageBuildPage.value = 1
    await load()
    await router.push({ name: 'image-build-detail', params: { buildId: build.id } })
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '构建失败')
  } finally {
    buildingImage.value = false
  }
}

function goBack() {
  router.push({ name: 'project-detail', params: { projectId: props.projectId } })
}

function handleViewLogs() {
  activeTab.value = 'runtime'
}

function handleConfigureAccess() {
  activeTab.value = 'config'
}

function handleViewAllBuilds() {
  activeTab.value = 'builds'
}

function handleAccessService() {
  ElMessage.info('请在配置中设置访问地址')
}

function handleDeleteService() {
  deleteDialogVisible.value = true
}

function handleDeleteConfirm() {
  deleteDialogVisible.value = false
  ElMessage.info('删除服务功能开发中')
}

onMounted(load)
watch(() => [props.projectId, props.serviceId], () => {
  imageBuildPage.value = 1
  load()
})
watch(() => route.query.env, () => {
  editingSection.value = ''
  refreshEnvironmentData(false)
})
</script>

<template>
  <div class="service-detail-page">
    <ServiceHeader
      :service-name="service?.name || '服务'"
      :service-status="runtimeStatusLabel"
      :service-status-desc="runtimeStatusDesc"
      :project-name="project?.name || ''"
      :project-id="projectId"
      :loading="loading"
      :can-restart="canRestart"
      :can-stop="canStop"
      @back="goBack"
      @deploy="() => { activeTab = 'deploy' }"
      @restart="restartContainer"
      @stop="stopContainer"
      @edit-config="() => { activeTab = 'config' }"
    />

    <div class="page-content">
      <div class="tabs-wrapper">
        <ElTabs v-model="activeTab" class="content-tabs">
          <ElTabPane label="概览" name="overview">
            <OverviewTab
              :service="service"
              :deployments="deployments"
              :image-builds="imageBuilds"
              :environment-statuses="environmentStatuses"
              :restarting="restarting"
              @view-all-deployments="() => { activeTab = 'deploy' }"
              @view-all-builds="() => { activeTab = 'builds' }"
              @view-logs="openEnvironmentLogs"
              @view-deployments="openEnvironmentDeployments"
              @restart-environment="restartContainer"
              @configure-environment="openEnvironmentConfig"
              @stop-environment="stopContainer"
            />
          </ElTabPane>
          <ElTabPane label="发布" name="deploy">
            <DeployTab
              :service="service"
              :deployments="deployments"
              :environments="enabledServiceEnvironments"
              v-model:environment-name="deployEnvironmentName"
              v-model:image-tag="imageTag"
              :deploying="deploying"
              @deploy="submitDeployment"
              @rollback="() => ElMessage.info('发布回滚功能开发中')"
            />
          </ElTabPane>
          <ElTabPane label="构建" name="builds">
            <BuildsTab
              :service="service"
              :image-builds="imageBuilds"
              :page="imageBuildPage"
              :page-size="IMAGE_BUILD_PAGE_SIZE"
              :total="imageBuildTotal"
              v-model:build-branch="buildBranch"
              v-model:build-tag="buildTag"
              v-model:build-tag-mode="buildTagMode"
              :image-build-branches="imageBuildBranches"
              :building-image="buildingImage"
              :branches-loading="branchesLoading"
              @build="submitImageBuild"
              @load-branches="loadImageBuildBranches"
              @page-change="loadImageBuilds"
            />
          </ElTabPane>
          <ElTabPane label="运行情况" name="runtime" class="service-detail-logs-pane">
            <RuntimeTab
              :environments="enabledServiceEnvironments"
              v-model:environment-name="selectedEnvironmentName"
              :container-status="containerStatus"
              :container-error="containerError"
              :resource-history="containerResourceHistory"
              :history-loading="resourceHistoryLoading"
              :history-error="resourceHistoryError"
              :container-logs="containerLogs"
              :logs-loading="logsLoading"
              :stopping="stopping"
              :restarting="restarting"
              :can-stop="canStop"
              :can-restart="canRestart"
              @refresh-runtime="refreshRuntime"
              @refresh-history="refreshContainerResourceHistory"
              @refresh-logs="refreshContainerLogs"
              @stop="stopContainer"
              @restart="restartContainer"
            />
          </ElTabPane>
          <ElTabPane label="配置" name="config">
            <div v-if="service" class="environment-toolbar">
              <span>配置环境</span>
              <ElSelect v-model="selectedEnvironmentName" size="small" style="width: 140px">
                <ElOption
                  v-for="environment in enabledServiceEnvironments"
                  :key="environment.environment_name"
                  :label="environment.environment_name"
                  :value="environment.environment_name"
                />
              </ElSelect>
            </div>
            <ConfigTab
              :service="service"
              :environment-service="runtimeServiceView"
              :environment-name="selectedEnvironmentName"
              :project-environments="projectEnvironments"
              :agents="agents"
              :networks="environmentNetworks"
              :editing-section="editingSection"
              :saving="savingService"
              :config-form="configForm"
              @start-edit="startEditSection"
              @cancel-edit="cancelEditSection"
              @save="submitConfigUpdate"
              @add-port="addPort"
              @remove-port="removePort"
              @add-env="addEnv"
              @remove-env="removeEnv"
              @add-volume="addVolume"
              @remove-volume="removeVolume"
              @enable-environment="enableEnvironment"
              @create-environment="createEnvironment"
              @delete-environment="deleteEnvironment"
            />
          </ElTabPane>
        </ElTabs>
      </div>
    </div>

    <ElDialog
      v-model="deleteDialogVisible"
      title="确认删除"
      width="400px"
      :close-on-click-modal="false"
    >
      <p>确定删除服务？此操作将删除服务配置和相关运行实例。</p>
      <template #footer>
        <ElButton @click="deleteDialogVisible = false">取消</ElButton>
        <ElButton type="danger" @click="handleDeleteConfirm">确认删除</ElButton>
      </template>
    </ElDialog>

    </div>
</template>
