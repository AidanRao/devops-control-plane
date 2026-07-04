<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import {
  ElButton,
  ElDialog,
  ElInput,
  ElMessage,
  ElOption,
  ElSelect,
  ElSwitch,
} from 'element-plus'
import { Delete, Plus, Upload } from '@element-plus/icons-vue'
import type { AgentInfo } from '@/entities/agent'
import type { DockerService, ServicePayload } from '@/entities/service'
import type { ProjectNetwork } from '@/entities/project-network'
import { fetchImageRepositories, type ImageRepository } from '@/entities/image-registry'
import {
  applyServiceConfigForm,
  createEnvRow,
  createPortRow,
  createServiceConfigForm,
  createVolumeRow,
  serviceConfigFormToPayload,
} from '@/features/services/config/model/serviceConfigForm'

const props = defineProps<{
  visible: boolean
  title: string
  submitText: string
  saving: boolean
  agents: AgentInfo[]
  networks?: ProjectNetwork[]
  service?: DockerService | null
  allowComposeImport?: boolean
  parseCompose?: (content: string) => Promise<ServicePayload>
}>()

const emit = defineEmits<{
  (event: 'update:visible', value: boolean): void
  (event: 'submit', payload: ServicePayload): void
}>()

const fileInput = ref<HTMLInputElement | null>(null)
const importingCompose = ref(false)
const composeFileName = ref('')
const imageRepositories = ref<ImageRepository[]>([])

const form = reactive(createServiceConfigForm())

function closeDialog() {
  if (!props.saving) emit('update:visible', false)
}

function firstAgentId() {
  return props.agents[0]?.device_id ?? ''
}

function resetForm() {
  composeFileName.value = ''
  applyServiceConfigForm(form, props.service, firstAgentId())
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
  if (!file || !props.parseCompose) return

  importingCompose.value = true
  try {
    const parsed = await props.parseCompose(await file.text())
    const defaultAgentId = form.defaultAgentId || firstAgentId()
    applyServiceConfigForm(form, parsed, defaultAgentId)
    composeFileName.value = file.name
    ElMessage.success('已从 Docker Compose 填充服务配置')
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || error?.message || '解析 Docker Compose 失败')
  } finally {
    importingCompose.value = false
  }
}

function submit() {
  try {
    emit('submit', serviceConfigFormToPayload(form))
  } catch (error) {
    ElMessage.warning((error as Error).message)
  }
}

watch(
  () => [props.visible, props.service, props.agents.length],
  () => {
    if (props.visible) resetForm()
  },
  { immediate: true },
)

watch(
  () => props.visible,
  async (visible) => {
    if (visible) imageRepositories.value = await fetchImageRepositories()
  },
  { immediate: true },
)
</script>

<template>
  <el-dialog
    :model-value="visible"
    :title="title"
    class="service-config-dialog"
    width="860px"
    destroy-on-close
    @update:model-value="(value: boolean) => emit('update:visible', value)"
  >
    <div class="service-form">
      <div v-if="allowComposeImport && parseCompose" class="compose-import">
        <input
          ref="fileInput"
          class="compose-file-input"
          type="file"
          accept=".yml,.yaml,application/x-yaml,text/yaml,text/plain"
          @change="importCompose"
        />
        <el-button :icon="Upload" :loading="importingCompose" :disabled="saving" @click="openComposePicker">
          导入 Docker Compose
        </el-button>
        <span class="compose-file-name">{{ composeFileName || '仅支持单容器 compose 文件' }}</span>
      </div>

      <div class="form-grid form-grid--primary">
        <el-input v-model="form.name" placeholder="服务名称" />
        <el-select v-model="form.defaultAgentId" filterable placeholder="默认 Agent">
          <el-option
            v-for="agent in agents"
            :key="agent.device_id"
            :label="agent.remark || agent.device_id"
            :value="agent.device_id"
          />
        </el-select>
        <el-input v-model="form.containerName" placeholder="容器名称" />
        <el-select v-model="form.imageRepositoryId" filterable placeholder="镜像仓库">
          <el-option
            v-for="repository in imageRepositories"
            :key="repository.id"
            :label="repository.full_name"
            :value="repository.id"
          />
        </el-select>
      </div>

      <section class="entry-section">
        <div class="section-head">
          <span>镜像构建</span>
          <el-switch v-model="form.buildEnabled" :disabled="saving" />
        </div>
        <div v-if="form.buildEnabled" class="form-grid form-grid--build">
          <el-select v-model="form.buildAgentId" filterable placeholder="构建 Agent">
            <el-option
              v-for="agent in agents"
              :key="agent.device_id"
              :label="agent.remark || agent.device_id"
              :value="agent.device_id"
            />
          </el-select>
          <el-input v-model="form.gitRepository" placeholder="Git 仓库，例如 git@example.com:team/app.git" />
          <el-input v-model="form.buildContextDir" placeholder="构建工作目录，例如 . 或 services/api" />
          <div class="section-head">
            <span>GitHub webhook</span>
            <el-switch v-model="form.githubWebhookEnabled" :disabled="saving" />
          </div>
          <el-input
            v-if="form.githubWebhookEnabled"
            v-model="form.githubWebhookSecret"
            type="password"
            show-password
            placeholder="GitHub webhook secret"
          />
        </div>
      </section>

      <section class="entry-section">
        <div class="section-head">
          <span>端口映射</span>
          <el-button size="small" :icon="Plus" @click="addPort">添加端口</el-button>
        </div>
        <div class="entry-table">
          <div class="entry-header entry-header--ports">
            <span>主机端口</span>
            <span>容器端口</span>
            <span />
          </div>
          <div v-for="row in form.ports" :key="row.id" class="entry-row entry-row--ports">
            <el-input v-model="row.host" placeholder="8080" />
            <el-input v-model="row.container" placeholder="80" />
            <el-button :icon="Delete" circle @click="removePort(row.id)" />
          </div>
          <div v-if="form.ports.length === 0" class="empty-line">未配置端口映射</div>
        </div>
      </section>

      <section class="entry-section">
        <div class="section-head">
          <span>环境变量</span>
          <el-button size="small" :icon="Plus" @click="addEnv">添加变量</el-button>
        </div>
        <div class="entry-table">
          <div class="entry-header entry-header--env">
            <span>名称</span>
            <span>值</span>
            <span />
          </div>
          <div v-for="row in form.env" :key="row.id" class="entry-row entry-row--env">
            <el-input v-model="row.key" placeholder="APP_ENV" />
            <el-input v-model="row.value" placeholder="prod" />
            <el-button :icon="Delete" circle @click="removeEnv(row.id)" />
          </div>
          <div v-if="form.env.length === 0" class="empty-line">未配置环境变量</div>
        </div>
      </section>

      <section class="entry-section">
        <div class="section-head">
          <span>卷挂载</span>
          <el-button size="small" :icon="Plus" @click="addVolume">添加挂载</el-button>
        </div>
        <div class="entry-table">
          <div class="entry-header entry-header--volumes">
            <span>来源路径</span>
            <span>容器路径</span>
            <span>选项</span>
            <span />
          </div>
          <div v-for="row in form.volumes" :key="row.id" class="entry-row entry-row--volumes">
            <el-input v-model="row.source" placeholder="/data/app" />
            <el-input v-model="row.target" placeholder="/app/data" />
            <el-input v-model="row.mode" placeholder="ro" />
            <el-button :icon="Delete" circle @click="removeVolume(row.id)" />
          </div>
          <div v-if="form.volumes.length === 0" class="empty-line">未配置卷挂载</div>
        </div>
      </section>

      <div class="form-grid form-grid--secondary">
        <el-select v-model="form.networkIds" multiple clearable collapse-tags collapse-tags-tooltip placeholder="Docker Network">
          <el-option
            v-for="network in networks || []"
            :key="network.id"
            :label="`${network.name} / ${network.docker_name}`"
            :value="network.id"
          />
        </el-select>
        <el-input v-model="form.restartPolicy" placeholder="重启策略" />
        <el-input v-model.number="form.healthCheckPort" type="number" placeholder="容器内健康检查端口，0 为跳过" />
        <el-input v-model="form.healthCheckPath" placeholder="健康检查路径，例如 /health" />
      </div>
      <div class="form-grid form-grid--numbers">
        <el-input v-model.number="form.healthCheckTimeoutSeconds" type="number" placeholder="超时秒数" />
        <el-input v-model.number="form.healthCheckIntervalSeconds" type="number" placeholder="间隔秒数" />
        <el-input v-model.number="form.healthCheckRetries" type="number" placeholder="重试次数" />
      </div>
    </div>
    <template #footer>
      <div class="dialog-actions">
        <el-button :disabled="saving" @click="closeDialog">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">{{ submitText }}</el-button>
      </div>
    </template>
  </el-dialog>
</template>

<style scoped>
.service-form {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.form-grid {
  display: grid;
  gap: 10px;
}
.form-grid--primary {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
.form-grid--secondary,
.form-grid--numbers {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}
.form-grid--build {
  grid-template-columns: repeat(3, minmax(0, 1fr));
  padding: 12px;
}
.compose-import {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 32px;
}
.compose-file-input {
  display: none;
}
.compose-file-name {
  min-width: 0;
  color: #64748b;
  font-size: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.entry-section {
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #ffffff;
}
.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border-bottom: 1px solid #eef2f7;
  color: #334155;
  font-size: 13px;
  font-weight: 600;
}
.entry-table {
  padding: 10px 12px 12px;
}
.entry-header,
.entry-row {
  display: grid;
  align-items: center;
  gap: 8px;
}
.entry-header {
  margin-bottom: 6px;
  color: #64748b;
  font-size: 12px;
}
.entry-row + .entry-row {
  margin-top: 8px;
}
.entry-header--ports,
.entry-row--ports,
.entry-header--env,
.entry-row--env {
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) 40px;
}
.entry-header--volumes,
.entry-row--volumes {
  grid-template-columns: minmax(0, 1.1fr) minmax(0, 1.1fr) minmax(72px, 0.5fr) 40px;
}
.empty-line {
  padding: 8px 0;
  color: #94a3b8;
  font-size: 12px;
}
.dialog-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
:deep(.service-config-dialog) {
  max-height: calc(100vh - 48px);
  margin-top: 24px !important;
  display: flex;
  flex-direction: column;
}
:deep(.service-config-dialog .el-dialog__body) {
  overflow: auto;
  padding-top: 12px;
}
@media (max-width: 760px) {
  .form-grid--primary,
  .form-grid--secondary,
  .form-grid--numbers,
  .form-grid--build,
  .entry-header--ports,
  .entry-row--ports,
  .entry-header--env,
  .entry-row--env,
  .entry-header--volumes,
  .entry-row--volumes {
    grid-template-columns: 1fr;
  }
  .compose-import {
    align-items: stretch;
    flex-direction: column;
  }
}
</style>
