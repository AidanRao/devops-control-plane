<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, Upload } from '@element-plus/icons-vue'
import { ElButton, ElRadio, ElRadioGroup, ElTooltip } from 'element-plus'
import { fetchAgents, type AgentInfo } from '@/entities/agent'
import {
  createService,
  parseComposeServiceConfig,
  type BuildPlatform,
} from '@/entities/service'
import { fetchProject, hasProjectPermission, type Project } from '@/entities/project'
import {
  fetchProjectNetworks,
  getLogicalProjectNetworks,
  type ProjectNetwork,
} from '@/entities/project-network'
import {
  fetchBuildPrecheck,
  startBuildPrecheck,
  type BuildPrecheck,
} from '@/features/services/create/api/serviceBuildPrecheckApi'
import {
  fetchImageRegistries,
  fetchImageRepositories,
  type ImageRegistry,
  type ImageRepository,
} from '@/entities/image-registry'
import {
  createEnvRow,
  createPortRow,
  createServiceCreateForm,
  createVolumeRow,
  serviceConfigFormToCreatePayload,
  serviceConfigToForm,
} from '@/features/services/config/model/serviceConfigForm'
import ServiceBasicStep from '@/features/services/create/ui/ServiceBasicStep.vue'
import ServiceBuildStep from '@/features/services/create/ui/ServiceBuildStep.vue'
import ServiceCreatePreview from '@/features/services/create/ui/ServiceCreatePreview.vue'
import ServiceCreateSteps from '@/features/services/create/ui/ServiceCreateSteps.vue'
import ServiceHealthCheckStep from '@/features/services/create/ui/ServiceHealthCheckStep.vue'
import ServiceReviewStep from '@/features/services/create/ui/ServiceReviewStep.vue'
import ServiceRuntimeStep from '@/features/services/create/ui/ServiceRuntimeStep.vue'
import {
  buildPrecheckSnapshot,
  canLeaveBuildStep,
  isPrecheckCurrent,
  type BuildPrecheckSnapshot,
} from '@/features/services/create/model/serviceBuildPrecheck'
import { UiModal, UiSkeleton } from '@/shared/ui'
import { notify } from '@/shared/lib/uiFeedback'
import {
  buildComposePreview,
  extractComposeImageReference,
  findComposeImageRepositoryCandidates,
  firstInvalidStep,
  SERVICE_CREATE_STEPS,
  validateWizardStep,
} from '@/features/services/create/model/serviceCreateWizard'
import '@/features/services/create/styles/serviceCreate.css'

const props = defineProps<{ projectId: string }>()
const router = useRouter()

const activeStep = ref(0)
const project = ref<Project | null>(null)
const agents = ref<AgentInfo[]>([])
const registries = ref<ImageRegistry[]>([])
const repositories = ref<ImageRepository[]>([])
const networks = ref<ProjectNetwork[]>([])
const loading = ref(false)
const loaded = ref(false)
const initialLoading = computed(() => !loaded.value)
const saving = ref(false)
const importingCompose = ref(false)
const composeFileName = ref('')
const composeCandidateDialogVisible = ref(false)
const composeCandidateImage = ref('')
const composeCandidateContent = ref('')
const composeCandidateFileName = ref('')
const composeCandidateRepositories = ref<ImageRepository[]>([])
const selectedComposeRepositoryId = ref('')
const fileInput = ref<HTMLInputElement | null>(null)
const form = reactive(createServiceCreateForm())
const precheck = ref<BuildPrecheck | null>(null)
const checkedSnapshot = ref<BuildPrecheckSnapshot | null>(null)
let precheckTimer: number | undefined
let precheckGeneration = 0
let precheckPollInFlight = false
let precheckPollFailures = 0

const composePreview = computed(() => buildComposePreview(form))
const lastStepIndex = computed(() => SERVICE_CREATE_STEPS.length - 1)
const defaultAgentName = computed(
  () => agents.value.find((agent) => agent.device_id === form.agentId)?.remark
    || form.agentId,
)
const buildAgentName = computed(
  () => agents.value.find((agent) => agent.device_id === form.buildAgentId)?.remark
    || form.buildAgentId,
)
const precheckState = computed<'idle' | 'running' | 'passed' | 'failed' | 'stale'>(() => {
  if (!form.buildEnabled || !precheck.value) return 'idle'
  if (!isPrecheckCurrent(form, checkedSnapshot.value)) return 'stale'
  if (precheck.value.status === 'Succeeded') return 'passed'
  if (precheck.value.status === 'Failed') return 'failed'
  return 'running'
})

async function load() {
  loading.value = true
  try {
    const projectData = await fetchProject(props.projectId)
    project.value = projectData
    if (!hasProjectPermission(projectData, 'project.write')) {
      notify.warning('你只有该项目的只读权限')
      await router.replace({ name: 'project-detail', params: { projectId: props.projectId } })
      return
    }
    const [agentData, registryData, repositoryData, networkData] = await Promise.all([
      fetchAgents(),
      fetchImageRegistries(),
      fetchImageRepositories(),
      fetchProjectNetworks(props.projectId),
    ])
    agents.value = agentData
    registries.value = registryData
    repositories.value = repositoryData
    networks.value = getLogicalProjectNetworks(networkData)
    const firstAgentId = agentData[0]?.device_id ?? ''
    if (!form.agentId) form.agentId = firstAgentId
    if (!form.buildAgentId) form.buildAgentId = firstAgentId
  } catch (error: any) {
    notify.error(error?.response?.data?.detail || '加载新建服务页面失败')
  } finally {
    loading.value = false
    loaded.value = true
  }
}

function goBack() {
  router.push({ name: 'project-detail', params: { projectId: props.projectId } })
}

function nextStep() {
  const message = validateWizardStep(form, activeStep.value)
  if (message) {
    notify.warning(message)
    return
  }
  if (activeStep.value === 1 && !guardBuildStep()) return
  activeStep.value = Math.min(activeStep.value + 1, lastStepIndex.value)
}

function previousStep() {
  activeStep.value = Math.max(activeStep.value - 1, 0)
}

function addPort() {
  form.ports.push(createPortRow())
}

function removePort(id: number) {
  form.ports = form.ports.filter((row) => row.id !== id)
}

function addEnv() {
  form.env.push(createEnvRow())
}

function removeEnv(id: number) {
  form.env = form.env.filter((row) => row.id !== id)
}

function addVolume() {
  form.volumes.push(createVolumeRow())
}

function removeVolume(id: number) {
  form.volumes = form.volumes.filter((row) => row.id !== id)
}

function syncSelectedNetworks() {
  const selected = form.networkIds
    .map((id) => networks.value.find((network) => network.id === id))
    .filter((network): network is ProjectNetwork => Boolean(network))
  form.networkNames = selected.map((network) => network.name)
  form.networkDockerNames = selected.map((network) => network.name)
}

function openComposePicker() {
  fileInput.value?.click()
}

function applyParsedComposeConfig(parsed: Awaited<ReturnType<typeof parseComposeServiceConfig>>, fileName: string) {
  const runtime = serviceConfigToForm({
    ...parsed.production,
    agent_id: form.agentId || agents.value[0]?.device_id || '',
  }, form.agentId || agents.value[0]?.device_id)
  form.name = parsed.service.name
  form.imageRepositoryId = parsed.service.image_repository_id
  form.imageRepositoryName =
    repositories.value.find((repository) => repository.id === form.imageRepositoryId)?.full_name ?? ''
  form.containerBaseName = runtime.containerBaseName
  form.ports = runtime.ports
  form.env = runtime.env
  form.volumes = runtime.volumes
  form.restartPolicy = runtime.restartPolicy
  resetPrecheck()
  composeFileName.value = fileName
  activeStep.value = 0
}

function replaceComposeImageReference(content: string, imageReference: string) {
  return content.replace(
    /^(\s*image\s*:\s*)['"]?[^'"\n#]+['"]?(\s*(?:#.*)?)$/m,
    `$1${JSON.stringify(imageReference)}$2`,
  )
}

function openComposeRepositorySelector(content: string, fileName: string, imageReference: string, candidates: ImageRepository[]) {
  composeCandidateImage.value = imageReference
  composeCandidateContent.value = content
  composeCandidateFileName.value = fileName
  composeCandidateRepositories.value = candidates
  selectedComposeRepositoryId.value = candidates[0]?.id ?? ''
  composeCandidateDialogVisible.value = true
}

function registryTitle(repository: ImageRepository) {
  return registries.value.find((registry) => registry.id === repository.registry_id)?.name
    || repository.registry_url
    || '镜像源'
}

async function confirmComposeRepository() {
  const repository = composeCandidateRepositories.value.find(
    (item) => item.id === selectedComposeRepositoryId.value,
  )
  if (!repository) {
    notify.warning('请选择镜像仓库')
    return
  }

  importingCompose.value = true
  try {
    const parsed = await parseComposeServiceConfig(
      props.projectId,
      replaceComposeImageReference(composeCandidateContent.value, repository.full_name),
    )
    applyParsedComposeConfig(parsed, composeCandidateFileName.value)
    composeCandidateDialogVisible.value = false
    notify.success('已使用选择的镜像仓库填充服务配置')
  } catch (error: any) {
    notify.error(error?.response?.data?.detail || error?.message || '解析 Docker Compose 失败')
  } finally {
    importingCompose.value = false
  }
}

function stopPrecheckPolling() {
  if (precheckTimer !== undefined) {
    window.clearInterval(precheckTimer)
    precheckTimer = undefined
  }
}

function resetPrecheck() {
  stopPrecheckPolling()
  precheckGeneration += 1
  precheckPollFailures = 0
  precheck.value = null
  checkedSnapshot.value = null
}

async function pollBuildPrecheck(generation: number) {
  if (
    !precheck.value
    || generation !== precheckGeneration
    || precheckPollInFlight
  ) return
  precheckPollInFlight = true
  try {
    const result = await fetchBuildPrecheck(props.projectId, precheck.value.id)
    if (generation !== precheckGeneration) return
    precheckPollFailures = 0
    precheck.value = result
    if (result.status === 'Succeeded' || result.status === 'Failed') {
      stopPrecheckPolling()
    }
  } catch (error: any) {
    if (generation !== precheckGeneration) return
    if (error?.response?.status === 404) {
      resetPrecheck()
      notify.warning('检查结果已过期，请重新检查')
    } else {
      precheckPollFailures += 1
      if (precheckPollFailures === 1) {
        notify.warning('检查状态获取失败，正在重试')
      }
    }
  } finally {
    precheckPollInFlight = false
  }
}

async function runBuildPrecheck() {
  const message = validateWizardStep(form, 1)
  if (message) {
    notify.warning(message)
    return
  }
  stopPrecheckPolling()
  const generation = ++precheckGeneration
  precheckPollFailures = 0
  const snapshot = buildPrecheckSnapshot(form)
  checkedSnapshot.value = snapshot
  try {
    precheck.value = await startBuildPrecheck(props.projectId, {
      agent_id: snapshot.agentId,
      github_installation_id: snapshot.githubInstallationId,
      github_repository_id: snapshot.githubRepositoryId,
      github_repository_full_name: snapshot.githubRepositoryFullName,
      git_ref: snapshot.gitRef,
      dockerfile_path: snapshot.dockerfilePath,
      build_context_dir: snapshot.buildContextDir,
      multi_platform_enabled: snapshot.multiPlatformEnabled,
      platforms: snapshot.platforms as BuildPlatform[],
    })
    precheckTimer = window.setInterval(
      () => pollBuildPrecheck(generation),
      500,
    )
    await pollBuildPrecheck(generation)
  } catch (error: any) {
    resetPrecheck()
    notify.error(error?.response?.data?.detail || '启动镜像构建检查失败')
  }
}

function guardBuildStep(): boolean {
  const validation = validateWizardStep(form, 1)
  if (validation) {
    notify.warning(validation)
    return false
  }
  const gate = canLeaveBuildStep(
    form,
    precheck.value?.status ?? null,
    checkedSnapshot.value,
  )
  if (!gate.allowed) {
    notify.warning(gate.message ?? '请先完成构建检查')
    return false
  }
  return true
}

function selectStep(target: number) {
  if (activeStep.value === 1 && target > 1 && !guardBuildStep()) return
  activeStep.value = target
}

async function importCompose(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return

  importingCompose.value = true
  try {
    const content = await file.text()
    const parsed = await parseComposeServiceConfig(props.projectId, content)
    applyParsedComposeConfig(parsed, file.name)
    notify.success('已从 Docker Compose 填充服务配置')
  } catch (error: any) {
    const content = await file.text()
    const imageReference = extractComposeImageReference(content)
    const candidates = findComposeImageRepositoryCandidates(imageReference, repositories.value)
    if (candidates.length) {
      openComposeRepositorySelector(content, file.name, imageReference, candidates)
      return
    }
    notify.error(error?.response?.data?.detail || error?.message || '解析 Docker Compose 失败')
  } finally {
    importingCompose.value = false
  }
}

async function submit() {
  const invalidStep = firstInvalidStep(form)
  if (invalidStep >= 0) {
    activeStep.value = invalidStep
    notify.warning(validateWizardStep(form, invalidStep))
    return
  }
  if (!guardBuildStep()) {
    activeStep.value = 1
    return
  }

  saving.value = true
  try {
    const service = await createService(props.projectId, serviceConfigFormToCreatePayload(form))
    await router.push({
      name: 'service-overview',
      params: { projectId: props.projectId, serviceId: service.id },
    })
  } catch (error: any) {
    if (error instanceof Error && !(error as { response?: unknown }).response) {
      notify.warning(error.message)
    } else {
      notify.error(error?.response?.data?.detail || '创建服务失败')
    }
  } finally {
    saving.value = false
  }
}

watch(() => form.buildEnabled, (enabled) => {
  if (!enabled) resetPrecheck()
})
watch(() => form.networkIds, syncSelectedNetworks, { deep: true })

onMounted(load)
watch(() => props.projectId, () => {
  project.value = null
  agents.value = []
  registries.value = []
  repositories.value = []
  networks.value = []
  loaded.value = false
  void load()
})
onBeforeUnmount(stopPrecheckPolling)
</script>

<template>
  <main class="service-create-page" :aria-busy="initialLoading || undefined">
    <header class="service-create-header">
      <div class="service-create-title">
        <button type="button" class="service-create-back" @click="goBack">
          <ArrowLeft />
          <span>返回项目</span>
        </button>
        <div>
          <p v-if="!initialLoading">{{ project?.name || '项目' }} / SERVICES</p>
          <UiSkeleton v-else width="180px" />
          <h1>新建服务</h1>
        </div>
      </div>
      <div class="service-create-import">
        <input
          ref="fileInput"
          type="file"
          accept=".yml,.yaml,application/x-yaml,text/yaml,text/plain"
          @change="importCompose"
        />
        <ElButton
          :icon="Upload"
          :loading="importingCompose"
          :disabled="saving"
          @click="openComposePicker"
        >
          导入 Docker Compose
        </ElButton>
        <span v-if="composeFileName">{{ composeFileName }}</span>
      </div>
    </header>

    <div v-if="initialLoading" class="service-create-skeleton" aria-hidden="true">
      <div class="service-create-skeleton__steps">
        <div v-for="step in 5" :key="step"><UiSkeleton variant="circle" width="30px" height="30px" /><UiSkeleton width="88px" /></div>
      </div>
      <div class="service-create-layout">
        <section class="service-create-form-card service-create-skeleton__form">
          <UiSkeleton width="180px" height="24px" />
          <UiSkeleton width="340px" />
          <div class="service-create-skeleton__fields">
            <div v-for="field in 6" :key="field"><UiSkeleton width="92px" /><UiSkeleton variant="rect" height="36px" /></div>
          </div>
          <footer class="service-create-actions"><UiSkeleton variant="rect" width="68px" height="36px" /><span class="service-create-actions__spacer" /><UiSkeleton variant="rect" width="92px" height="36px" /><UiSkeleton variant="rect" width="82px" height="36px" /></footer>
        </section>
        <aside class="service-create-skeleton__preview"><UiSkeleton width="120px" height="22px" /><UiSkeleton variant="rect" height="108px" /><UiSkeleton :lines="4" /></aside>
      </div>
    </div>

    <template v-else>
    <ServiceCreateSteps :active="activeStep" @select="selectStep" />

    <div class="service-create-layout">
      <section class="service-create-form-card">
        <ServiceBasicStep
          v-if="activeStep === 0"
          :form="form"
          :agents="agents"
          :repositories="repositories"
          :disabled="saving"
        />
        <ServiceBuildStep
          v-else-if="activeStep === 1"
          :form="form"
          :agents="agents"
          :disabled="saving"
          :precheck="precheck"
          :precheck-state="precheckState"
          @check="runBuildPrecheck"
        />
        <ServiceRuntimeStep
          v-else-if="activeStep === 2"
          :form="form"
          :networks="networks"
          :disabled="saving"
          @add-port="addPort"
          @remove-port="removePort"
          @add-env="addEnv"
          @remove-env="removeEnv"
          @add-volume="addVolume"
          @remove-volume="removeVolume"
        />
        <ServiceHealthCheckStep
          v-else-if="activeStep === 3"
          :form="form"
          :disabled="saving"
        />
        <ServiceReviewStep
          v-else
          :form="form"
          :agent-name="defaultAgentName"
          :build-agent-name="buildAgentName"
        />

        <footer class="service-create-actions">
          <ElButton :disabled="saving" @click="goBack">取消</ElButton>
          <ElButton v-if="activeStep > 0" :disabled="saving" @click="previousStep">上一步</ElButton>
          <span class="service-create-actions__spacer" />
          <ElTooltip content="暂未开放" placement="top">
            <span><ElButton disabled>保存草稿</ElButton></span>
          </ElTooltip>
          <ElButton v-if="activeStep < lastStepIndex" type="primary" :disabled="saving" @click="nextStep">
            下一步
          </ElButton>
          <ElButton v-else type="primary" :loading="saving" @click="submit">创建服务</ElButton>
        </footer>
      </section>

      <ServiceCreatePreview
        :form="form"
        :compose="composePreview"
        :agent-name="defaultAgentName"
      />
    </div>
    </template>

    <UiModal
      v-model:open="composeCandidateDialogVisible"
      title="选择镜像仓库"
      size="lg"
      description="Docker Compose 中的镜像未包含完整仓库路径，请确认要使用的仓库。"
      :busy="importingCompose"
      :dirty="Boolean(selectedComposeRepositoryId)"
      confirm-text="确认使用"
      :confirm-disabled="!selectedComposeRepositoryId"
      @confirm="confirmComposeRepository"
    >
      <div class="compose-repository-dialog">
        <p>
          Docker Compose 中的镜像 <strong>{{ composeCandidateImage }}</strong>
          不是完整仓库路径，已根据仓库名称自动匹配到以下候选项。请确认新服务要使用的镜像仓库。
        </p>
        <ElRadioGroup v-model="selectedComposeRepositoryId" class="compose-repository-options">
          <ElRadio
            v-for="repository in composeCandidateRepositories"
            :key="repository.id"
            :label="repository.id"
            border
          >
            <span class="compose-repository-option">
              <span class="compose-repository-option__path">{{ repository.full_name }}</span>
              <span class="compose-repository-option__badge">{{ registryTitle(repository) }}</span>
            </span>
          </ElRadio>
        </ElRadioGroup>
      </div>
    </UiModal>
  </main>
</template>
