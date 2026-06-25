<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, Upload } from '@element-plus/icons-vue'
import { ElButton, ElMessage, ElTooltip } from 'element-plus'
import { fetchAgents, type AgentInfo } from '@/api/agents'
import {
  createService,
  fetchProject,
  parseComposeServiceConfig,
  type Project,
} from '@/api/deployments'
import {
  fetchImageRepositories,
  type ImageRepository,
} from '@/api/imageRegistries'
import {
  createEnvRow,
  createPortRow,
  createServiceConfigForm,
  createVolumeRow,
  serviceConfigFormToPayload,
  serviceConfigToForm,
} from '@/features/services/config/model/serviceConfigForm'
import ServiceBasicStep from '@/features/services/create/components/ServiceBasicStep.vue'
import ServiceBuildStep from '@/features/services/create/components/ServiceBuildStep.vue'
import ServiceCreatePreview from '@/features/services/create/components/ServiceCreatePreview.vue'
import ServiceCreateSteps from '@/features/services/create/components/ServiceCreateSteps.vue'
import ServiceReviewStep from '@/features/services/create/components/ServiceReviewStep.vue'
import ServiceRuntimeStep from '@/features/services/create/components/ServiceRuntimeStep.vue'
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
const agents = ref<AgentInfo[]>([])
const repositories = ref<ImageRepository[]>([])
const loading = ref(false)
const saving = ref(false)
const importingCompose = ref(false)
const composeFileName = ref('')
const fileInput = ref<HTMLInputElement | null>(null)
const form = reactive(createServiceConfigForm())

const composePreview = computed(() => buildComposePreview(form))
const defaultAgentName = computed(
  () => agents.value.find((agent) => agent.device_id === form.defaultAgentId)?.remark
    || form.defaultAgentId,
)
const buildAgentName = computed(
  () => agents.value.find((agent) => agent.device_id === form.buildAgentId)?.remark
    || form.buildAgentId,
)

async function load() {
  loading.value = true
  try {
    const [projectData, agentData, repositoryData] = await Promise.all([
      fetchProject(props.projectId),
      fetchAgents(),
      fetchImageRepositories(),
    ])
    project.value = projectData
    agents.value = agentData
    repositories.value = repositoryData
    const firstAgentId = agentData[0]?.device_id ?? ''
    if (!form.defaultAgentId) form.defaultAgentId = firstAgentId
    if (!form.buildAgentId) form.buildAgentId = firstAgentId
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

function openComposePicker() {
  fileInput.value?.click()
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

onMounted(load)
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

    <ServiceCreateSteps :active="activeStep" @select="activeStep = $event" />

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
        />
        <ServiceRuntimeStep
          v-else-if="activeStep === 2"
          :form="form"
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
