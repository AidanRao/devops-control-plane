<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, Upload } from '@element-plus/icons-vue'
import { ElButton, ElMessage, ElTooltip } from 'element-plus'
import { fetchAgents, type AgentInfo } from '@/entities/agent'
import {
  createService,
  parseComposeServiceConfig,
  type BuildPlatform,
} from '@/entities/service'
import { fetchProject, fetchProjectEnvironments, type Project, type ProjectEnvironment } from '@/entities/project'
import { fetchProjectNetworks, type ProjectNetwork } from '@/entities/project-network'
import {
  fetchBuildPrecheck,
  startBuildPrecheck,
  type BuildPrecheck,
} from '@/features/services/create/api/serviceBuildPrecheckApi'
import {
  fetchImageRepositories,
  type ImageRepository,
} from '@/entities/image-registry'
import {
  createEnvRow,
  createPortRow,
  createServiceConfigForm,
  createVolumeRow,
  serviceConfigFormToPayload,
  serviceConfigToForm,
} from '@/features/services/config/model/serviceConfigForm'
import ServiceBasicStep from '@/features/services/create/ui/ServiceBasicStep.vue'
import ServiceBuildStep from '@/features/services/create/ui/ServiceBuildStep.vue'
import ServiceCreatePreview from '@/features/services/create/ui/ServiceCreatePreview.vue'
import ServiceCreateSteps from '@/features/services/create/ui/ServiceCreateSteps.vue'
import ServiceReviewStep from '@/features/services/create/ui/ServiceReviewStep.vue'
import ServiceRuntimeStep from '@/features/services/create/ui/ServiceRuntimeStep.vue'
import {
  buildPrecheckSnapshot,
  canLeaveBuildStep,
  isPrecheckCurrent,
  type BuildPrecheckSnapshot,
} from '@/features/services/create/model/serviceBuildPrecheck'
import {
  buildComposePreview,
  firstInvalidStep,
  validateWizardStep,
} from '@/features/services/create/model/serviceCreateWizard'
import '@/features/services/create/styles/serviceCreate.css'

const props = defineProps<{ projectId: string }>()
const router = useRouter()

const activeStep = ref(0)
const project = ref<Project | null>(null)
const projectEnvironments = ref<ProjectEnvironment[]>([])
const agents = ref<AgentInfo[]>([])
const repositories = ref<ImageRepository[]>([])
const networks = ref<ProjectNetwork[]>([])
const loading = ref(false)
const saving = ref(false)
const importingCompose = ref(false)
const composeFileName = ref('')
const fileInput = ref<HTMLInputElement | null>(null)
const form = reactive(createServiceConfigForm())
const precheck = ref<BuildPrecheck | null>(null)
const checkedSnapshot = ref<BuildPrecheckSnapshot | null>(null)
let precheckTimer: number | undefined
let precheckGeneration = 0

const composePreview = computed(() => buildComposePreview(form))
const defaultAgentName = computed(
  () => agents.value.find((agent) => agent.device_id === form.defaultAgentId)?.remark
    || form.defaultAgentId,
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
    const [projectData, environmentData, agentData, repositoryData, networkData] = await Promise.all([
      fetchProject(props.projectId),
      fetchProjectEnvironments(props.projectId),
      fetchAgents(),
      fetchImageRepositories(),
      fetchProjectNetworks(props.projectId),
    ])
    project.value = projectData
    projectEnvironments.value = environmentData
    agents.value = agentData
    repositories.value = repositoryData
    networks.value = networkData
    const firstAgentId = agentData[0]?.device_id ?? ''
    if (!form.defaultAgentId) form.defaultAgentId = firstAgentId
    if (!form.buildAgentId) form.buildAgentId = firstAgentId
    if (!form.enabledEnvironmentNames.length) {
      const defaultEnvironment = environmentData.find((environment) => environment.is_default) ?? environmentData[0]
      form.enabledEnvironmentNames = defaultEnvironment ? [defaultEnvironment.name] : []
    }
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '加载新建服务页面失败')
  } finally {
    loading.value = false
  }
}

function goBack() {
  router.push({ name: 'project-detail', params: { projectId: props.projectId } })
}

function nextStep() {
  const message = validateWizardStep(form, activeStep.value)
  if (message) {
    ElMessage.warning(message)
    return
  }
  if (activeStep.value === 1 && !guardBuildStep()) return
  activeStep.value = Math.min(activeStep.value + 1, 3)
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
  form.networkDockerNames = selected.map((network) => network.docker_name)
}

function openComposePicker() {
  fileInput.value?.click()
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
  precheck.value = null
  checkedSnapshot.value = null
}

async function pollBuildPrecheck(generation: number) {
  if (!precheck.value || generation !== precheckGeneration) return
  try {
    const result = await fetchBuildPrecheck(precheck.value.id)
    if (generation !== precheckGeneration) return
    precheck.value = result
    if (result.status === 'Succeeded' || result.status === 'Failed') {
      stopPrecheckPolling()
    }
  } catch (error: any) {
    if (generation !== precheckGeneration) return
    stopPrecheckPolling()
    if (error?.response?.status === 404) {
      resetPrecheck()
      ElMessage.warning('检查结果已过期，请重新检查')
    } else {
      ElMessage.error('检查状态获取失败')
    }
  }
}

async function runBuildPrecheck() {
  const message = validateWizardStep(form, 1)
  if (message) {
    ElMessage.warning(message)
    return
  }
  stopPrecheckPolling()
  const generation = ++precheckGeneration
  const snapshot = buildPrecheckSnapshot(form)
  checkedSnapshot.value = snapshot
  try {
    precheck.value = await startBuildPrecheck({
      agent_id: snapshot.agentId,
      git_repository: snapshot.gitRepository,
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
    ElMessage.error(error?.response?.data?.detail || '启动镜像构建检查失败')
  }
}

function guardBuildStep(): boolean {
  const validation = validateWizardStep(form, 1)
  if (validation) {
    ElMessage.warning(validation)
    return false
  }
  const gate = canLeaveBuildStep(
    form,
    precheck.value?.status ?? null,
    checkedSnapshot.value,
  )
  if (!gate.allowed) {
    ElMessage.warning(gate.message)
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
    const parsed = await parseComposeServiceConfig(props.projectId, await file.text())
    const nextForm = serviceConfigToForm(parsed, form.defaultAgentId || agents.value[0]?.device_id)
    nextForm.imageRepositoryName =
      repositories.value.find((repository) => repository.id === nextForm.imageRepositoryId)?.full_name ?? ''
    Object.assign(form, nextForm)
    resetPrecheck()
    composeFileName.value = file.name
    activeStep.value = 0
    ElMessage.success('已从 Docker Compose 填充服务配置')
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || error?.message || '解析 Docker Compose 失败')
  } finally {
    importingCompose.value = false
  }
}

async function submit() {
  const invalidStep = firstInvalidStep(form)
  if (invalidStep >= 0) {
    activeStep.value = invalidStep
    ElMessage.warning(validateWizardStep(form, invalidStep))
    return
  }
  if (!guardBuildStep()) {
    activeStep.value = 1
    return
  }

  saving.value = true
  try {
    const service = await createService(props.projectId, serviceConfigFormToPayload(form))
    await router.push({
      name: 'service-detail',
      params: { projectId: props.projectId, serviceId: service.id },
    })
  } catch (error: any) {
    if (error instanceof Error && !(error as { response?: unknown }).response) {
      ElMessage.warning(error.message)
    } else {
      ElMessage.error(error?.response?.data?.detail || '创建服务失败')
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
onBeforeUnmount(stopPrecheckPolling)
</script>

<template>
  <main v-loading="loading" class="service-create-page">
    <header class="service-create-header">
      <div class="service-create-title">
        <button type="button" class="service-create-back" @click="goBack">
          <ArrowLeft />
          <span>返回项目</span>
        </button>
        <div>
          <p>{{ project?.name || '项目' }} / SERVICES</p>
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
          :project-environments="projectEnvironments"
          :disabled="saving"
          @add-port="addPort"
          @remove-port="removePort"
          @add-env="addEnv"
          @remove-env="removeEnv"
          @add-volume="addVolume"
          @remove-volume="removeVolume"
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
          <ElButton v-if="activeStep < 3" type="primary" :disabled="saving" @click="nextStep">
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
  </main>
</template>
