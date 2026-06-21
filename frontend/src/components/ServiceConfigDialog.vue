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
import type { AgentInfo } from '@/api/agents'
import type { DockerService, ServicePayload } from '@/api/deployments'

interface PortRow {
  id: number
  host: string
  container: string
}

interface EnvRow {
  id: number
  key: string
  value: string
}

interface VolumeRow {
  id: number
  source: string
  target: string
  mode: string
}

const props = defineProps<{
  visible: boolean
  title: string
  submitText: string
  saving: boolean
  agents: AgentInfo[]
  service?: DockerService | null
  allowComposeImport?: boolean
  parseCompose?: (content: string) => Promise<ServicePayload>
}>()

const emit = defineEmits<{
  (event: 'update:visible', value: boolean): void
  (event: 'submit', payload: ServicePayload): void
}>()

let nextRowId = 1
const fileInput = ref<HTMLInputElement | null>(null)
const importingCompose = ref(false)
const composeFileName = ref('')

const form = reactive({
  name: '',
  defaultAgentId: '',
  containerName: '',
  imageRepository: '',
  buildEnabled: false,
  buildAgentId: '',
  gitRepository: '',
  buildContextDir: '.',
  network: '',
  restartPolicy: 'unless-stopped',
  healthCheckPort: 0,
  healthCheckPath: '/',
  healthCheckTimeoutSeconds: 5,
  healthCheckIntervalSeconds: 2,
  healthCheckRetries: 5,
  ports: [] as PortRow[],
  env: [] as EnvRow[],
  volumes: [] as VolumeRow[],
})

function newId() {
  const id = nextRowId
  nextRowId += 1
  return id
}

function closeDialog() {
  if (!props.saving) emit('update:visible', false)
}

function firstAgentId() {
  return props.agents[0]?.device_id ?? ''
}

function parsePort(value: string): PortRow {
  const parts = value.split(':')
  const host = parts.length > 1 ? parts.slice(0, -1).join(':') : ''
  const container = parts.length > 1 ? parts[parts.length - 1] : parts[0] ?? ''
  return { id: newId(), host, container }
}

function parseVolume(value: string): VolumeRow {
  const [source = '', target = '', ...modeParts] = value.split(':')
  return { id: newId(), source, target, mode: modeParts.join(':') }
}

function applyConfig(config?: Partial<ServicePayload | DockerService> | null) {
  Object.assign(form, {
    name: config?.name ?? '',
    defaultAgentId: config?.default_agent_id || firstAgentId(),
    containerName: config?.container_name ?? '',
    imageRepository: config?.image_repository ?? '',
    buildEnabled: config?.build_enabled ?? false,
    buildAgentId: config?.build_agent_id || firstAgentId(),
    gitRepository: config?.git_repository ?? '',
    buildContextDir: config?.build_context_dir ?? '.',
    network: config?.network ?? '',
    restartPolicy: config?.restart_policy ?? 'unless-stopped',
    healthCheckPort: config?.health_check_port ?? 0,
    healthCheckPath: config?.health_check_path ?? '/',
    healthCheckTimeoutSeconds: config?.health_check_timeout_seconds ?? 5,
    healthCheckIntervalSeconds: config?.health_check_interval_seconds ?? 2,
    healthCheckRetries: config?.health_check_retries ?? 5,
    ports: (config?.ports ?? []).map(parsePort),
    env: Object.entries(config?.env ?? {}).map(([key, value]) => ({
      id: newId(),
      key,
      value,
    })),
    volumes: (config?.volumes ?? []).map(parseVolume),
  })
}

function resetForm() {
  composeFileName.value = ''
  applyConfig(props.service)
}

function addPort() {
  form.ports.push({ id: newId(), host: '', container: '' })
}

function removePort(id: number) {
  form.ports = form.ports.filter((row) => row.id !== id)
}

function addEnv() {
  form.env.push({ id: newId(), key: '', value: '' })
}

function removeEnv(id: number) {
  form.env = form.env.filter((row) => row.id !== id)
}

function addVolume() {
  form.volumes.push({ id: newId(), source: '', target: '', mode: '' })
}

function removeVolume(id: number) {
  form.volumes = form.volumes.filter((row) => row.id !== id)
}

function compactPorts() {
  const ports: string[] = []
  for (const row of form.ports) {
    const host = row.host.trim()
    const container = row.container.trim()
    if (!host && !container) continue
    if (!host || !container) throw new Error('端口映射需要同时填写主机端口和容器端口')
    ports.push(`${host}:${container}`)
  }
  return ports
}

function compactEnv() {
  const env: Record<string, string> = {}
  for (const row of form.env) {
    const key = row.key.trim()
    if (!key && !row.value.trim()) continue
    if (!key) throw new Error('环境变量名称不能为空')
    env[key] = row.value
  }
  return env
}

function compactVolumes() {
  const volumes: string[] = []
  for (const row of form.volumes) {
    const source = row.source.trim()
    const target = row.target.trim()
    const mode = row.mode.trim()
    if (!source && !target) continue
    if (!source || !target) throw new Error('卷挂载需要同时填写来源路径和容器路径')
    volumes.push(mode ? `${source}:${target}:${mode}` : `${source}:${target}`)
  }
  return volumes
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
    applyConfig({ ...parsed, default_agent_id: parsed.default_agent_id || defaultAgentId })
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
    const payload: ServicePayload = {
      name: form.name.trim(),
      default_agent_id: form.defaultAgentId.trim(),
      container_name: form.containerName.trim(),
      image_repository: form.imageRepository.trim(),
      build_enabled: form.buildEnabled,
      build_agent_id: form.buildEnabled ? form.buildAgentId.trim() : '',
      git_repository: form.buildEnabled ? form.gitRepository.trim() : '',
      build_context_dir: form.buildEnabled ? form.buildContextDir.trim() || '.' : '.',
      ports: compactPorts(),
      env: compactEnv(),
      volumes: compactVolumes(),
      network: form.network.trim(),
      restart_policy: form.restartPolicy.trim() || 'unless-stopped',
      health_check_port: Number(form.healthCheckPort) || 0,
      health_check_path: form.healthCheckPath.trim() || '/',
      health_check_timeout_seconds: Number(form.healthCheckTimeoutSeconds) || 5,
      health_check_interval_seconds: Number(form.healthCheckIntervalSeconds) || 2,
      health_check_retries: Number(form.healthCheckRetries) || 5,
    }

    if (!payload.name || !payload.default_agent_id || !payload.container_name || !payload.image_repository) {
      ElMessage.warning('服务名称、Agent、容器名和镜像仓库不能为空')
      return
    }

    if (payload.build_enabled && (!payload.build_agent_id || !payload.git_repository || !payload.build_context_dir)) {
      ElMessage.warning('启用镜像构建时需要填写构建 Agent、Git 仓库和工作目录')
      return
    }

    emit('submit', payload)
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
        <el-input v-model="form.imageRepository" placeholder="镜像仓库，例如 registry.example.com/team/app" />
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
        <el-input v-model="form.network" placeholder="Docker network" />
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
