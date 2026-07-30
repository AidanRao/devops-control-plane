<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElButton, ElInput, ElTabPane, ElTabs } from 'element-plus'
import {
  fetchContainerLogs,
  fetchContainerStatus,
  refreshContainerStatus as refreshContainerStatusLive,
  fetchService,
  deleteServiceEnvironment,
  createServiceEnvironment,
  restartServiceContainer,
  stopServiceContainer,
  updateService,
  updateServiceEnvironment,
  type ContainerLogs,
  type ContainerStatus,
  type DockerService,
  type CreateServiceEnvironmentPayload,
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
  fetchProject,
  fetchProjectEnvironments,
  type Project,
  type ProjectEnvironment,
} from '@/entities/project'
import {
  fetchProjectNetworks,
  getLogicalProjectNetworks,
  type ProjectNetwork,
} from '@/entities/project-network'
import { fetchAgents, type AgentInfo } from '@/entities/agent'
import ServiceHeader from '@/widgets/service-detail/ui/ServiceHeader.vue'
import BuildsTab from '@/widgets/service-detail/ui/tabs/BuildsTab.vue'
import ConfigTab from '@/widgets/service-detail/ui/tabs/ConfigTab.vue'
import DeployTab from '@/widgets/service-detail/ui/tabs/DeployTab.vue'
import DeliveryTab from '@/widgets/service-detail/ui/tabs/DeliveryTab.vue'
import OverviewTab from '@/widgets/service-detail/ui/tabs/OverviewTab.vue'
import RuntimeTab from '@/widgets/service-detail/ui/tabs/RuntimeTab.vue'
import '@/widgets/service-detail/styles/serviceDetail.css'
import {
  applyServiceCreateForm,
  createEnvRow,
  createPortRow,
  createServiceCreateForm,
  createVolumeRow,
  serviceConfigFormToEnvironmentPayload,
  serviceConfigFormToDefinitionPayload,
  serviceConfigToForm,
  type ServiceConfigSectionKey,
} from '@/features/services/config/model/serviceConfigForm'
import type { EnvRowInput } from '@/features/services/config/model/serviceConfigForm'
import { resolveBuildBranch } from '@/features/services/create/model/serviceCreateWizard'
import { confirm, notify } from '@/shared/lib/uiFeedback'

const props = defineProps<{ projectId: string; serviceId: string }>()
const router = useRouter()
const route = useRoute()
const IMAGE_BUILD_PAGE_SIZE = 10

const validTabs = ['overview', 'deploy', 'delivery', 'builds', 'runtime', 'config']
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
const branchesLoaded = ref(false)
const configMetadataProjectId = ref('')
const configMetadataLoadingProjectId = ref('')
const agents = ref<AgentInfo[]>([])
const networks = ref<ProjectNetwork[]>([])
const loading = ref(false)
const deploying = ref(false)
const buildingImage = ref(false)
const branchesLoading = ref(false)
const savingService = ref(false)
const containerStatus = ref<ContainerStatus | null>(null)
const environmentStatuses = ref<Record<string, ContainerStatus | null>>({})
const containerLogs = ref<ContainerLogs | null>(null)
const containerLoading = ref(false)
const logsLoading = ref(false)
const containerError = ref('')
const logsError = ref('')
const stopping = ref(false)
const restarting = ref(false)
const imageTag = ref('')
const deployEnvironmentName = ref('')
const buildBranch = ref('')
const buildTag = ref('')
const buildTagMode = ref<'Auto' | 'Manual'>('Auto')
const editingSection = ref<ServiceConfigSectionKey | ''>('')
const configInitial = ref('')

const configForm = reactive(createServiceCreateForm())
const configDirty = computed(() => Boolean(editingSection.value) && JSON.stringify(configForm) !== configInitial.value)
const environmentScopedSections = new Set<ServiceConfigSectionKey>([
  'environment-basic',
  'branch-tracking',
  'ports',
  'env',
  'volumes',
])

const serviceEnvironments = computed(() => service.value?.environments ?? [])

const selectedEnvironmentName = computed({
  get: () => {
    const requested = typeof route.query.env === 'string' ? route.query.env : ''
    if (requested && serviceEnvironments.value.some((item) => item.environment_name === requested)) {
      return requested
    }
    return serviceEnvironments.value.find((item) => item.environment_name === 'production')?.environment_name
      || serviceEnvironments.value[0]?.environment_name || 'production'
  },
  set: (value: string) => {
    router.replace({ query: { ...route.query, env: value || undefined } })
  },
})

const selectedServiceEnvironment = computed<ServiceEnvironment | null>(() => {
  return serviceEnvironments.value.find((item) => item.environment_name === selectedEnvironmentName.value) ?? null
})

const logicalNetworks = computed(() => getLogicalProjectNetworks(networks.value))

function productionBranch(serviceData: DockerService | null): string {
  const tracking = serviceData?.environments.find(
    (environment) => environment.environment_name === 'production',
  )?.branch_tracking
  return tracking?.enabled && tracking.operator === 'is'
    ? tracking.branches[0] ?? ''
    : ''
}

function firstAgentId() {
  return agents.value[0]?.device_id ?? ''
}

function startEditSection(section: ServiceConfigSectionKey) {
  if (section === 'basic') {
    // “基本信息”同时包含服务级字段（服务名称、镜像仓库）与环境级字段（基础容器名），
    // 需分别加载再合并，避免单侧数据被默认值覆盖
    const environmentForm = serviceConfigToForm(selectedServiceEnvironment.value, firstAgentId())
    applyServiceCreateForm(configForm, service.value, firstAgentId())
    configForm.agentId = environmentForm.agentId
    configForm.containerBaseName = environmentForm.containerBaseName
    configForm.remark = environmentForm.remark
    configForm.memoryLimitMb = environmentForm.memoryLimitMb
    configForm.cpuLimit = environmentForm.cpuLimit
    configForm.restartPolicy = environmentForm.restartPolicy
    configForm.ports = environmentForm.ports
    configForm.env = environmentForm.env
    configForm.volumes = environmentForm.volumes
  } else {
    const source = environmentScopedSections.has(section) ? selectedServiceEnvironment.value : service.value
    applyServiceCreateForm(configForm, source, firstAgentId())
  }
  if ((environmentScopedSections.has(section) || section === 'basic') && selectedServiceEnvironment.value) {
    configForm.branchTrackingEnabled = selectedServiceEnvironment.value.branch_tracking.enabled
    configForm.branchMatchOperator = selectedServiceEnvironment.value.branch_tracking.operator
    configForm.branchMatchValues = [...selectedServiceEnvironment.value.branch_tracking.branches]
  }
  configInitial.value = JSON.stringify(configForm)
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

async function deletePort(id: string) {
  startEditSection('ports')
  configForm.ports = configForm.ports.filter((row) => row.mappingId !== id)
  await submitConfigUpdate()
}

function addEnv() {
  configForm.env.push(createEnvRow())
}

function addEnvValues(variables: EnvRowInput[]) {
  for (const variable of variables) {
    configForm.env.push({ ...createEnvRow(), ...variable })
  }
}

function removeEnv(id: number) {
  configForm.env = configForm.env.filter((row) => row.id !== id)
}

async function deleteEnv(key: string) {
  startEditSection('env')
  configForm.env = configForm.env.filter((row) => row.key !== key)
  await submitConfigUpdate()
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
    if (editingSection.value && environmentScopedSections.has(editingSection.value)) {
      const environmentPayload = serviceConfigFormToEnvironmentPayload(configForm)
      await updateServiceEnvironment(
        props.projectId,
        props.serviceId,
        selectedEnvironmentName.value,
        environmentPayload,
      )
      service.value = await fetchService(props.projectId, props.serviceId)
    } else if (editingSection.value === 'basic') {
      const payload = serviceConfigFormToDefinitionPayload(configForm)
      await updateService(props.projectId, props.serviceId, payload)
      const environmentPayload = serviceConfigFormToEnvironmentPayload(configForm)
      await updateServiceEnvironment(
        props.projectId,
        props.serviceId,
        selectedEnvironmentName.value,
        environmentPayload,
      )
      service.value = await fetchService(props.projectId, props.serviceId)
    } else {
      const payload = serviceConfigFormToDefinitionPayload(configForm)
      service.value = await updateService(props.projectId, props.serviceId, payload)
    }
    editingSection.value = ''
    notify.success('服务配置已保存')
  } catch (error: any) {
    if (error instanceof Error && !(error as { response?: unknown }).response) {
      notify.warning(error.message)
    } else {
      notify.error(error?.response?.data?.detail || '保存服务配置失败')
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
const deliveryEnvironmentStatuses = computed<Record<string, ContainerStatus | null>>(() => {
  const statuses = { ...environmentStatuses.value }
  if (containerStatus.value) {
    statuses[selectedEnvironmentName.value] = containerStatus.value
  }
  return statuses
})

async function load() {
  loading.value = true
  try {
    const [projectData, serviceData, imageBuildData, deploymentData] = await Promise.all([
      fetchProject(props.projectId),
      fetchService(props.projectId, props.serviceId),
      fetchImageBuilds(props.projectId, props.serviceId, imageBuildPage.value, IMAGE_BUILD_PAGE_SIZE),
      fetchDeployments(props.projectId, props.serviceId),
    ])
    project.value = projectData
    service.value = serviceData
    deployEnvironmentName.value = selectedEnvironmentName.value
    buildBranch.value = productionBranch(serviceData)
    imageBuildBranches.value = []
    branchesLoaded.value = false
    deployments.value = deploymentData
    imageBuilds.value = imageBuildData.items
    imageBuildPage.value = imageBuildData.page
    imageBuildTotal.value = imageBuildData.total

    await Promise.all([
      refreshAllEnvironmentStatuses(),
      activeTab.value === 'builds' ? ensureImageBuildBranches() : Promise.resolve(),
      activeTab.value === 'config' ? ensureConfigMetadata() : Promise.resolve(),
      activeTab.value === 'runtime' ? refreshContainerLogs(false) : Promise.resolve(),
    ])
  } finally {
    loading.value = false
  }
}

async function ensureConfigMetadata() {
  if (
    configMetadataProjectId.value === props.projectId
    || configMetadataLoadingProjectId.value === props.projectId
  ) return
  const projectId = props.projectId
  configMetadataLoadingProjectId.value = projectId
  try {
    const [environmentData, agentData, networkData] = await Promise.all([
      fetchProjectEnvironments(projectId),
      fetchAgents(),
      fetchProjectNetworks(projectId),
    ])
    if (projectId !== props.projectId) return
    projectEnvironments.value = environmentData
    agents.value = agentData
    networks.value = networkData
    configMetadataProjectId.value = projectId
  } catch (error: any) {
    if (projectId === props.projectId) {
      notify.error(error?.response?.data?.detail || '读取服务配置依赖数据失败')
    }
  } finally {
    if (configMetadataLoadingProjectId.value === projectId) {
      configMetadataLoadingProjectId.value = ''
    }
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
  containerLogs.value = null
  await Promise.all([
    refreshContainerStatus(showMessage, false),
    activeTab.value === 'runtime' ? refreshContainerLogs(false) : Promise.resolve(),
  ])
}

async function refreshAllEnvironmentStatuses() {
  if (!service.value) return
  const entries = await Promise.all(
    serviceEnvironments.value.map(async (environment) => {
      try {
        const status = await fetchContainerStatus(props.projectId, props.serviceId, environment.environment_name)
        return [environment.environment_name, status] as const
      } catch {
        return [environment.environment_name, null] as const
      }
    }),
  )
  environmentStatuses.value = Object.fromEntries(entries)
  containerStatus.value = environmentStatuses.value[selectedEnvironmentName.value] ?? null
}

async function refreshContainerStatus(
  showMessage = true,
  force = false,
  environmentName = selectedEnvironmentName.value,
) {
  containerLoading.value = true
  try {
    const status = force
      ? await refreshContainerStatusLive(props.projectId, props.serviceId, environmentName)
      : await fetchContainerStatus(props.projectId, props.serviceId, environmentName)
    environmentStatuses.value = {
      ...environmentStatuses.value,
      [environmentName]: status,
    }
    if (environmentName === selectedEnvironmentName.value) containerStatus.value = status
    containerError.value = ''
    if (showMessage) notify.success('容器状态已刷新')
  } catch (e: any) {
    if (!force && environmentName === selectedEnvironmentName.value) containerStatus.value = null
    containerError.value = e?.response?.data?.detail || '读取容器状态失败'
    if (showMessage) notify.error(containerError.value)
  } finally {
    containerLoading.value = false
  }
}

async function refreshContainerLogs(showMessage = true) {
  logsLoading.value = true
  try {
    containerLogs.value = await fetchContainerLogs(props.projectId, props.serviceId, selectedEnvironmentName.value)
    logsError.value = ''
    if (showMessage) notify.success('容器日志已刷新')
  } catch (e: any) {
    containerLogs.value = null
    logsError.value = e?.response?.data?.detail || '读取容器日志失败'
    if (showMessage) notify.error(logsError.value)
  } finally {
    logsLoading.value = false
  }
}

async function refreshRuntime(showMessage = true) {
  await Promise.all([
    refreshContainerStatus(false, true),
    refreshContainerLogs(false),
  ])
  if (showMessage && !containerError.value && !logsError.value) {
    notify.success('容器运行信息已刷新')
  }
}

async function refreshAfterContainerAction(environmentName: string) {
  await refreshContainerStatus(false, true, environmentName)
  if (activeTab.value === 'runtime' && environmentName === selectedEnvironmentName.value) {
    await refreshContainerLogs(false)
  }
}

async function stopContainer(environmentName = selectedEnvironmentName.value) {
  stopping.value = true
  try {
    await stopServiceContainer(props.projectId, props.serviceId, environmentName)
    notify.success('停止命令已执行')
    await refreshAfterContainerAction(environmentName)
  } catch (e: any) {
    notify.error(e?.response?.data?.detail || '停止容器失败')
  } finally {
    stopping.value = false
  }
}

async function restartContainer(environmentName = selectedEnvironmentName.value) {
  restarting.value = true
  try {
    await restartServiceContainer(props.projectId, props.serviceId, environmentName)
    notify.success('重启命令已执行')
    await refreshAfterContainerAction(environmentName)
  } catch (e: any) {
    notify.error(e?.response?.data?.detail || '重启容器失败')
  } finally {
    restarting.value = false
  }
}

function openEnvironmentLogs(environmentName: string) {
  router.replace({ query: { ...route.query, env: environmentName, tab: 'runtime' } })
}

function openEnvironmentDeployments(environmentName: string) {
  deployEnvironmentName.value = environmentName
  router.replace({ query: { ...route.query, env: environmentName, tab: 'deploy' } })
}

function openEnvironmentConfig(environmentName: string) {
  router.replace({ query: { ...route.query, env: environmentName, tab: 'config' } })
}

async function enableEnvironment(payload: CreateServiceEnvironmentPayload) {
  try {
    await createServiceEnvironment(props.projectId, props.serviceId, payload)
    service.value = await fetchService(props.projectId, props.serviceId)
    selectedEnvironmentName.value = payload.environment_name
    deployEnvironmentName.value = payload.environment_name
    notify.success('服务环境已添加')
    await refreshAllEnvironmentStatuses()
  } catch (error: any) {
    notify.error(error?.response?.data?.detail || '启用服务环境失败')
  }
}

async function createEnvironment(payload: {
  environmentName: string
  agentId: string
  importVariablesFromEnvironmentName?: string
}) {
  await enableEnvironment({
    environment_name: payload.environmentName,
    agent_id: payload.agentId,
    import_variables_from_environment_name: payload.importVariablesFromEnvironmentName || null,
  })
}

async function deleteEnvironment() {
  try {
    const environmentName = selectedEnvironmentName.value
    await deleteServiceEnvironment(props.projectId, props.serviceId, environmentName)
    service.value = await fetchService(props.projectId, props.serviceId)
    selectedEnvironmentName.value = serviceEnvironments.value.find((item) => item.environment_name === 'production')?.environment_name
      || serviceEnvironments.value[0]?.environment_name || 'production'
    deployEnvironmentName.value = selectedEnvironmentName.value
    notify.success('服务环境已删除')
    await refreshAllEnvironmentStatuses()
  } catch (error: any) {
    notify.error(error?.response?.data?.detail || '删除服务环境失败')
  }
}

async function submitDeployment() {
  const environmentName = deployEnvironmentName.value.trim()
  if (!environmentName) {
    notify.warning('请选择发布环境')
    return
  }
  const tag = imageTag.value.trim()
  if (!tag) {
    notify.warning('镜像 tag 不能为空')
    return
  }
  if (tag.includes('/') || tag.includes(':')) {
    notify.warning('只填写 tag，不填写完整镜像')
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
    notify.error(e?.response?.data?.detail || '发布失败')
  } finally {
    deploying.value = false
  }
}

async function loadImageBuildBranches(showMessage = true) {
  branchesLoading.value = true
  try {
    imageBuildBranches.value = await fetchImageBuildBranches(props.projectId, props.serviceId)
    branchesLoaded.value = true
    buildBranch.value = resolveBuildBranch(
      imageBuildBranches.value,
      productionBranch(service.value) || buildBranch.value,
    )
    if (showMessage) notify.success('分支列表已刷新')
  } catch (e: any) {
    imageBuildBranches.value = []
    notify.error(e?.response?.data?.detail || '读取分支列表失败')
  } finally {
    branchesLoading.value = false
  }
}

async function ensureImageBuildBranches() {
  if (
    !service.value?.build.enabled
    || branchesLoading.value
    || branchesLoaded.value
  ) {
    return
  }
  await loadImageBuildBranches(false)
}

async function submitImageBuild() {
  if (!service.value?.build.enabled) {
    notify.warning('当前服务未启用镜像构建')
    return
  }
  const branch = buildBranch.value.trim()
  const tag = buildTag.value.trim()
  const tagMode = buildTagMode.value
  const selectedBranch = imageBuildBranches.value.find((item) => item.name === branch)
  const commitSha = selectedBranch?.commit_sha || ''
  if (!branch) {
    notify.warning('请选择构建分支')
    return
  }
  if (tagMode === 'Auto' && !commitSha) {
    notify.warning('自动生成 tag 需要先刷新分支 commit')
    return
  }
  if (tagMode === 'Manual' && !tag) {
    notify.warning('镜像 tag 不能为空')
    return
  }
  if (tagMode === 'Manual' && (tag.includes('/') || tag.includes(':'))) {
    notify.warning('只填写 tag，不填写完整镜像')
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
    notify.error(e?.response?.data?.detail || '构建失败')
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
  notify.info('请在配置中设置访问地址')
}

async function handleDeleteService() {
  const confirmed = await confirm({
    title: '删除服务？',
    description: '此操作将删除服务配置和相关运行实例，且无法撤销。',
    confirmText: '删除服务',
    tone: 'danger',
  })
  if (confirmed) notify.info('删除服务功能开发中')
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
watch(activeTab, (tab) => {
  if (tab === 'builds') {
    ensureImageBuildBranches()
  }
  if (tab === 'config') {
    ensureConfigMetadata()
  }
  if (tab === 'runtime' && !containerLogs.value && !logsLoading.value) {
    refreshContainerLogs(false)
  }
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
              :environments="serviceEnvironments"
              v-model:environment-name="deployEnvironmentName"
              v-model:image-tag="imageTag"
              :deploying="deploying"
              @deploy="submitDeployment"
              @rollback="() => notify.info('发布回滚功能开发中')"
            />
          </ElTabPane>
          <ElTabPane label="Delivery" name="delivery">
            <DeliveryTab
              :project-id="projectId"
              :service-id="serviceId"
              :github-repository-full-name="service?.build.github_repository_full_name || ''"
              :environment-statuses="deliveryEnvironmentStatuses"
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
              :project-id="projectId"
              :service-id="serviceId"
              :environments="serviceEnvironments"
              v-model:environment-name="selectedEnvironmentName"
              :container-status="containerStatus"
              :container-error="containerError"
              :container-logs="containerLogs"
              :logs-loading="logsLoading"
              :stopping="stopping"
              :restarting="restarting"
              :can-stop="canStop"
              :can-restart="canRestart"
              @refresh-runtime="refreshRuntime"
              @refresh-logs="refreshContainerLogs"
              @stop="stopContainer"
              @restart="restartContainer"
            />
          </ElTabPane>
          <ElTabPane label="配置" name="config">
            <ConfigTab
              :service="service"
              :environment-service="selectedServiceEnvironment"
              :environment-name="selectedEnvironmentName"
              :service-environments="serviceEnvironments"
              :project-environments="projectEnvironments"
              :agents="agents"
              :networks="logicalNetworks"
              :editing-section="editingSection"
              :saving="savingService"
              :config-form="configForm"
              :config-dirty="configDirty"
              @start-edit="startEditSection"
              @cancel-edit="cancelEditSection"
              @save="submitConfigUpdate"
              @add-port="addPort"
              @remove-port="removePort"
              @delete-port="deletePort"
              @add-env="addEnv"
              @add-env-values="addEnvValues"
              @remove-env="removeEnv"
              @delete-env="deleteEnv"
              @add-volume="addVolume"
              @remove-volume="removeVolume"
              @create-environment="createEnvironment"
              @delete-environment="deleteEnvironment"
              @select-environment="(name) => { selectedEnvironmentName = name }"
            />
          </ElTabPane>
        </ElTabs>
      </div>
    </div>
    </div>
</template>
