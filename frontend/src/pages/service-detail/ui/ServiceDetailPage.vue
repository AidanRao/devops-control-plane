<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRouter, useRoute } from 'vue-router'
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
  fetchServices,
  type ContainerLogs,
  type ContainerStatus,
  type DockerService,
  type CreateServiceEnvironmentPayload,
  type ServiceEnvironment,
} from '@/entities/service'
import { fetchDeployments, type Deployment } from '@/entities/deployment'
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
  fetchProjects,
  hasProjectPermission,
  type Project,
  type ProjectEnvironment,
} from '@/entities/project'
import {
  fetchProjectNetworks,
  getLogicalProjectNetworks,
  type ProjectNetwork,
} from '@/entities/project-network'
import { fetchAgents, type AgentInfo } from '@/entities/agent'
import ServicePageNav from '@/widgets/service-detail/ui/ServicePageNav.vue'
import ServiceTopBar from '@/widgets/service-detail/ui/ServiceTopBar.vue'
import ServicePageSkeleton from '@/widgets/service-detail/ui/ServicePageSkeleton.vue'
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
import CreateDeploymentModal from '@/features/deployment-create/ui/CreateDeploymentModal.vue'
import { confirm, notify } from '@/shared/lib/uiFeedback'

const props = defineProps<{ projectId: string; serviceId: string }>()
const router = useRouter()
const route = useRoute()
const IMAGE_BUILD_PAGE_SIZE = 10

const SETTINGS_TABS = {
  general: 'General',
  environments: 'Environments',
  network: 'Network',
  'health-check': 'Health Check',
  'build-and-deployment': 'Build and Deployment',
} as const

type SettingsTabKey = keyof typeof SETTINGS_TABS

function settingsTabFromRoute(): SettingsTabKey {
  const requested = typeof route.query.tab === 'string' ? route.query.tab : ''
  return requested in SETTINGS_TABS ? requested as SettingsTabKey : 'general'
}

const activeSettingsTab = computed(settingsTabFromRoute)
const locationLabel = computed(() => {
  if (route.name === 'service-settings') return `Settings / ${SETTINGS_TABS[activeSettingsTab.value]}`
  const labels: Record<string, string> = {
    'service-overview': 'Overview',
    'service-delivery': 'Delivery',
    'service-builds': 'Builds',
    'service-runtime': 'Runtime',
  }
  return labels[String(route.name)] || 'Overview'
})

const project = ref<Project | null>(null)
const canWrite = computed(() => hasProjectPermission(project.value, 'project.write'))
const projects = ref<Project[]>([])
const projectEnvironments = ref<ProjectEnvironment[]>([])
const service = ref<DockerService | null>(null)
const services = ref<DockerService[]>([])
const projectSwitcherError = ref('')
const serviceSwitcherError = ref('')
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
const contextLoading = ref(false)
const contextLoaded = ref(false)
const activePageLoading = ref(false)
const activePageLoadedKey = ref('')
const contextInitialLoading = computed(() => !contextLoaded.value)
const routeDataKey = computed(() => `${props.projectId}:${props.serviceId}:${String(route.name)}`)
const activePageInitialLoading = computed(() => activePageLoading.value
  && activePageLoadedKey.value !== routeDataKey.value)
const pageInitialLoading = computed(() => contextInitialLoading.value || activePageInitialLoading.value)
const pageSkeletonVariant = computed<'builds' | 'runtime'>(() => {
  if (route.name === 'service-builds') return 'builds'
  return 'runtime'
})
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
const deploymentModalOpen = ref(false)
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
  if (!canWrite.value) return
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
  if (!canWrite.value) return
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

const canRestart = computed(() => canWrite.value && containerStatus.value?.exists === true)
const canStop = computed(() => canWrite.value && containerStatus.value?.running === true)
const deliveryEnvironmentStatuses = computed<Record<string, ContainerStatus | null>>(() => {
  const statuses = { ...environmentStatuses.value }
  if (containerStatus.value) {
    statuses[selectedEnvironmentName.value] = containerStatus.value
  }
  return statuses
})

async function load() {
  contextLoading.value = true
  projectSwitcherError.value = ''
  serviceSwitcherError.value = ''
  try {
    const projectListPromise = fetchProjects().catch(() => {
      projectSwitcherError.value = 'Unable to load projects'
      return []
    })
    const serviceListPromise = fetchServices(props.projectId).catch(() => {
      serviceSwitcherError.value = 'Unable to load services'
      return []
    })
    const [projectData, serviceData, projectList, serviceList] = await Promise.all([
      fetchProject(props.projectId),
      fetchService(props.projectId, props.serviceId),
      projectListPromise,
      serviceListPromise,
    ])
    project.value = projectData
    service.value = serviceData
    projects.value = projectList
    services.value = serviceList
    buildBranch.value = productionBranch(serviceData)
    imageBuildBranches.value = []
    branchesLoaded.value = false
  } catch (error: any) {
    notify.error(error?.response?.data?.detail || '加载服务页面失败')
  } finally {
    contextLoading.value = false
    contextLoaded.value = true
  }
  if (service.value) await loadRouteData()
}

async function loadActivePage() {
  const key = routeDataKey.value
  activePageLoading.value = true
  try {
  if (!service.value) return
  if (route.name === 'service-overview') {
    imageBuildPage.value = 1
    const [, deploymentData] = await Promise.all([
      loadImageBuilds(1),
      fetchDeployments(props.projectId, props.serviceId),
      refreshAllEnvironmentStatuses(),
    ])
    deployments.value = deploymentData
    return
  }
  if (route.name === 'service-delivery') {
    await refreshAllEnvironmentStatuses()
    return
  }
  if (route.name === 'service-builds') {
    imageBuildPage.value = 1
    await loadImageBuilds(1)
    await ensureImageBuildBranches()
    return
  }
  if (route.name === 'service-runtime') {
    await Promise.all([
      refreshAllEnvironmentStatuses(),
      refreshContainerLogs(false),
    ])
    return
  }
  if (route.name === 'service-settings') {
    await ensureConfigMetadata()
  }
  } finally {
    if (key === routeDataKey.value) {
      activePageLoading.value = false
      activePageLoadedKey.value = key
    }
  }
}

async function loadRouteData() {
  try {
    await loadActivePage()
  } catch (error: any) {
    notify.error(error?.response?.data?.detail || '加载服务模块失败')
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
  containerLogs.value = null
  await Promise.all([
    refreshContainerStatus(showMessage, false),
    route.name === 'service-runtime' ? refreshContainerLogs(false) : Promise.resolve(),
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
  if (route.name === 'service-runtime' && environmentName === selectedEnvironmentName.value) {
    await refreshContainerLogs(false)
  }
}

async function stopContainer(environmentName = selectedEnvironmentName.value) {
  if (!canWrite.value) return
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
  if (!canWrite.value) return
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
  router.push({
    name: 'service-runtime',
    params: { projectId: props.projectId, serviceId: props.serviceId },
    query: { env: environmentName },
  })
}

function openEnvironmentDeployments(environmentName: string) {
  router.push({
    name: 'service-delivery',
    params: { projectId: props.projectId, serviceId: props.serviceId },
    query: { env: environmentName },
  })
}

function openEnvironmentConfig(environmentName: string) {
  if (!canWrite.value) return
  router.push({
    name: 'service-settings',
    params: { projectId: props.projectId, serviceId: props.serviceId },
    query: { tab: 'environments', env: environmentName },
  })
}

async function enableEnvironment(payload: CreateServiceEnvironmentPayload) {
  if (!canWrite.value) return
  try {
    await createServiceEnvironment(props.projectId, props.serviceId, payload)
    service.value = await fetchService(props.projectId, props.serviceId)
    selectedEnvironmentName.value = payload.environment_name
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
  if (!canWrite.value) return
  try {
    const environmentName = selectedEnvironmentName.value
    await deleteServiceEnvironment(props.projectId, props.serviceId, environmentName)
    service.value = await fetchService(props.projectId, props.serviceId)
    await router.replace({
      name: 'service-settings',
      params: { projectId: props.projectId, serviceId: props.serviceId },
      query: { tab: 'environments' },
    })
    notify.success('服务环境已删除')
    await refreshAllEnvironmentStatuses()
  } catch (error: any) {
    notify.error(error?.response?.data?.detail || '删除服务环境失败')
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
  if (!canWrite.value) return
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

function navigateServicePage(name: string, query?: Record<string, string>) {
  router.push({
    name,
    params: { projectId: props.projectId, serviceId: props.serviceId },
    query,
  })
}

function selectProject(projectId: string) {
  router.push({ name: 'project-detail', params: { projectId } })
}

function clearProject() {
  router.push({ name: 'projects' })
}

function selectService(serviceId: string) {
  router.push({
    name: 'service-overview',
    params: { projectId: props.projectId, serviceId },
  })
}

function clearService() {
  router.push({ name: 'project-detail', params: { projectId: props.projectId } })
}

function createServicePage() {
  if (!canWrite.value) return
  const target = router.resolve({
    name: 'service-create',
    params: { projectId: props.projectId },
  })
  window.open(target.href, '_blank', 'noopener,noreferrer')
}

async function normalizeSettingsRoute() {
  if (route.name !== 'service-settings') return
  const requested = typeof route.query.tab === 'string' ? route.query.tab : ''
  if (requested in SETTINGS_TABS) return
  await router.replace({
    query: {
      ...route.query,
      tab: 'general',
    },
  })
}

function selectEnvironmentName(name: string) {
  selectedEnvironmentName.value = name
}

async function confirmSettingsNavigation() {
  if (!configDirty.value) {
    cancelEditSection()
    return true
  }
  const accepted = await confirm({
    title: '放弃未保存的设置？',
    description: '当前编辑内容尚未保存，离开后这些修改将丢失。',
    confirmText: '放弃修改',
    tone: 'danger',
  })
  if (accepted) cancelEditSection()
  return accepted
}

onBeforeRouteUpdate(async (to, from) => {
  const leavingSettingsTab = from.name === 'service-settings' && (
    to.name !== 'service-settings'
    || to.query.tab !== from.query.tab
    || to.query.env !== from.query.env
  )
  if (!leavingSettingsTab) return true
  return confirmSettingsNavigation()
})

onBeforeRouteLeave(async (to, from) => {
  if (from.name !== 'service-settings') return true
  return confirmSettingsNavigation()
})

onMounted(async () => {
  await normalizeSettingsRoute()
  await load()
})
watch(() => [props.projectId, props.serviceId, route.name], async (next, previous) => {
  const [projectId, serviceId] = next
  const [previousProjectId, previousServiceId] = previous
  if (projectId !== previousProjectId || serviceId !== previousServiceId) {
    imageBuildPage.value = 1
    deployments.value = []
    imageBuilds.value = []
    environmentStatuses.value = {}
    containerLogs.value = null
    configMetadataProjectId.value = ''
    project.value = null
    service.value = null
    projects.value = []
    services.value = []
    contextLoaded.value = false
    activePageLoadedKey.value = ''
    await load()
    return
  }
  await normalizeSettingsRoute()
  await loadRouteData()
})
watch(() => route.query.env, () => {
  editingSection.value = ''
  refreshEnvironmentData(false)
})
</script>

<template>
  <div class="service-detail-page">
    <ServiceTopBar
      :project="project"
      :service="service"
      :projects="projects"
      :services="services"
      :location-label="locationLabel"
      :loading="contextLoading"
      :initial-loading="contextInitialLoading"
      :can-write="canWrite"
      :project-switcher-error="projectSwitcherError"
      :service-switcher-error="serviceSwitcherError"
      @select-project="selectProject"
      @clear-project="clearProject"
      @select-service="selectService"
      @clear-service="clearService"
      @create-service="createServicePage"
    />
    <ServicePageNav :project-id="projectId" :service-id="serviceId" />

    <div class="page-content">
      <ServicePageSkeleton
        v-if="pageInitialLoading && (route.name === 'service-builds' || route.name === 'service-runtime')"
        :variant="pageSkeletonVariant"
      />
      <RouterView v-slot="{ Component }">
        <component
          :is="Component"
          v-if="route.name === 'service-overview'"
          :service="service"
          :deployments="deployments"
          :image-builds="imageBuilds"
          :environment-statuses="environmentStatuses"
          :initial-loading="pageInitialLoading"
          :restarting="restarting"
          :read-only="!canWrite"
          @view-all-deployments="navigateServicePage('service-delivery')"
          @view-all-builds="navigateServicePage('service-builds')"
          @view-logs="openEnvironmentLogs"
          @view-deployments="openEnvironmentDeployments"
          @restart-environment="restartContainer"
          @configure-environment="openEnvironmentConfig"
          @stop-environment="stopContainer"
        />
        <component
          :is="Component"
          v-else-if="route.name === 'service-delivery'"
          :project-id="projectId"
          :service-id="serviceId"
          :github-repository-full-name="service?.build.github_repository_full_name || ''"
          :environment-statuses="deliveryEnvironmentStatuses"
          :read-only="!canWrite"
          @create-deployment="deploymentModalOpen = true"
        />
        <component
          :is="Component"
          v-else-if="route.name === 'service-builds' && !pageInitialLoading"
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
          :read-only="!canWrite"
          @build="submitImageBuild"
          @load-branches="loadImageBuildBranches"
          @page-change="loadImageBuilds"
        />
        <component
          :is="Component"
          v-else-if="route.name === 'service-runtime' && !pageInitialLoading"
          class="service-detail-logs-pane"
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
          :read-only="!canWrite"
          @refresh-runtime="refreshRuntime"
          @refresh-logs="refreshContainerLogs"
          @stop="stopContainer"
          @restart="restartContainer"
        />
        <component
          :is="Component"
          v-else-if="route.name === 'service-settings'"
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
          :initial-loading="pageInitialLoading"
          :read-only="!canWrite"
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
          @select-environment="selectEnvironmentName"
        />
      </RouterView>
    </div>

    <CreateDeploymentModal
      v-if="canWrite"
      v-model:open="deploymentModalOpen"
      :project-id="projectId"
      :service-id="serviceId"
      :current-environment="selectedEnvironmentName"
    />
  </div>
</template>
