<script setup lang="ts">
import { computed, provide, ref, toRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { DockerService, ServiceEnvironment } from '@/entities/service'
import type { ProjectNetwork } from '@/entities/project-network'
import type { ProjectEnvironment } from '@/entities/project'
import type { AgentInfo } from '@/entities/agent'
import { ElButton, ElOption, ElSelect, ElSwitch, ElTag } from 'element-plus'
import { ArrowLeft, ChevronRight, Copy, Layers3, Plus, Server } from 'lucide-vue-next'
import BasicInfoSection from '@/features/services/config/ui/BasicInfoSection.vue'
import BuildEnabledSection from '@/features/services/config/ui/BuildEnabledSection.vue'
import BuildMachineSection from '@/features/services/config/ui/BuildMachineSection.vue'
import BuildSettingsSection from '@/features/services/config/ui/BuildSettingsSection.vue'
import BranchTrackingSection from '@/features/services/config/ui/BranchTrackingSection.vue'
import EnvironmentBasicSection from '@/features/services/config/ui/EnvironmentBasicSection.vue'
import EnvSection from '@/features/services/config/ui/EnvSection.vue'
import GitRepositorySection from '@/features/services/config/ui/GitRepositorySection.vue'
import HealthCheckSection from '@/features/services/config/ui/HealthCheckSection.vue'
import NetworkSection from '@/features/services/config/ui/NetworkSection.vue'
import PortsSection from '@/features/services/config/ui/PortsSection.vue'
import VolumesSection from '@/features/services/config/ui/VolumesSection.vue'
import ServiceSettingsLoadingState from '@/widgets/service-detail/ui/ServiceSettingsLoadingState.vue'
import type {
  EnvRowInput,
  ServiceCreateForm,
  ServiceConfigSectionKey,
} from '@/features/services/config/model/serviceConfigForm'
import { UiEnvironmentBadge, UiModal } from '@/shared/ui'
import { confirm } from '@/shared/lib/uiFeedback'

const props = withDefaults(defineProps<{
  service: DockerService | null
  environmentService: ServiceEnvironment | null
  environmentName: string
  serviceEnvironments: ServiceEnvironment[]
  projectEnvironments: ProjectEnvironment[]
  agents: AgentInfo[]
  networks: ProjectNetwork[]
  editingSection: ServiceConfigSectionKey | ''
  saving: boolean
  configForm: ServiceCreateForm
  configDirty: boolean
  initialLoading?: boolean
  readOnly?: boolean
}>(), { initialLoading: false, readOnly: false })
const route = useRoute()
const router = useRouter()

provide('service-config-dirty', toRef(props, 'configDirty'))

const emit = defineEmits<{
  startEdit: [section: ServiceConfigSectionKey]
  cancelEdit: []
  save: []
  addPort: []
  removePort: [id: number]
  deletePort: [id: string]
  addEnv: []
  addEnvValues: [variables: EnvRowInput[]]
  removeEnv: [id: number]
  deleteEnv: [key: string]
  addVolume: []
  removeVolume: [id: number]
  createEnvironment: [payload: {
    environmentName: string
    agentId: string
    importVariablesFromEnvironmentName?: string
  }]
  deleteEnvironment: []
  selectEnvironment: [name: string]
}>()

const createEnvironmentVisible = ref(false)
const selectedProjectEnvironmentName = ref('')
const selectedEnvironmentAgentId = ref('')
const importVariablesEnabled = ref(false)
const importVariablesFromEnvironmentName = ref('')
const environmentView = ref<'list' | 'detail'>(route.query.env ? 'detail' : 'list')
const createEnvironmentInitial = ref('')

const settingModules = [
  { key: 'general', label: 'General' },
  { key: 'environments', label: 'Environments' },
  { key: 'network', label: 'Network' },
  { key: 'health-check', label: 'Health Check' },
  { key: 'build-and-deployment', label: 'Build and Deployment' },
] as const
type SettingModuleKey = typeof settingModules[number]['key']

function routeSettingModule(): SettingModuleKey {
  const requested = typeof route.query.tab === 'string' ? route.query.tab : ''
  return settingModules.some(module => module.key === requested)
    ? requested as SettingModuleKey
    : 'general'
}

const activeModule = computed(routeSettingModule)

const selectedEnvironment = computed(() => {
  return props.serviceEnvironments.find((environment) => environment.environment_name === props.environmentName) ?? null
})

const existingEnvironmentNameSet = computed(() => {
  return new Set(props.serviceEnvironments.map((environment) => environment.environment_name))
})

const availableProjectEnvironments = computed(() => {
  return props.projectEnvironments.filter(
    (environment) => !existingEnvironmentNameSet.value.has(environment.name),
  )
})

const importSourceEnvironments = computed(() => props.serviceEnvironments)

const sortedServiceEnvironments = computed(() => {
  return [...props.serviceEnvironments].sort((a, b) => {
    if (a.environment_name === 'production') return -1
    if (b.environment_name === 'production') return 1
    return a.environment_name.localeCompare(b.environment_name)
  })
})

const canCreateEnvironment = computed(() => {
  return Boolean(
    selectedProjectEnvironmentName.value
    && selectedEnvironmentAgentId.value
    && (!importVariablesEnabled.value || importVariablesFromEnvironmentName.value),
  )
})
const createEnvironmentDirty = computed(() => JSON.stringify({
  environment: selectedProjectEnvironmentName.value,
  agent: selectedEnvironmentAgentId.value,
  importEnabled: importVariablesEnabled.value,
  importFrom: importVariablesFromEnvironmentName.value,
}) !== createEnvironmentInitial.value)

function createEnvironment() {
  if (props.readOnly) return
  if (!canCreateEnvironment.value) return
  emit('createEnvironment', {
    environmentName: selectedProjectEnvironmentName.value,
    agentId: selectedEnvironmentAgentId.value,
    importVariablesFromEnvironmentName: importVariablesEnabled.value
      ? importVariablesFromEnvironmentName.value
      : undefined,
  })
  createEnvironmentVisible.value = false
}

function openCreateEnvironmentDialog() {
  if (props.readOnly) return
  selectedProjectEnvironmentName.value = availableProjectEnvironments.value[0]?.name ?? ''
  selectedEnvironmentAgentId.value = selectedEnvironment.value?.agent_id || props.agents[0]?.device_id || ''
  importVariablesEnabled.value = false
  importVariablesFromEnvironmentName.value = importSourceEnvironments.value[0]?.environment_name ?? ''
  createEnvironmentInitial.value = JSON.stringify({
    environment: selectedProjectEnvironmentName.value,
    agent: selectedEnvironmentAgentId.value,
    importEnabled: importVariablesEnabled.value,
    importFrom: importVariablesFromEnvironmentName.value,
  })
  createEnvironmentVisible.value = true
}

const rootEl = ref<HTMLElement | null>(null)

function selectModule(module: SettingModuleKey) {
  // 各模块高度不同且共用一个滚动容器，切换前先复位滚动位置，
  // 避免浏览器回卷 scrollTop 导致侧栏与内容视觉跳动
  rootEl.value?.closest('.page-content')?.scrollTo({ top: 0 })
  router.push({
    name: 'service-settings',
    params: route.params,
    query: { tab: module },
  })
}

watch(activeModule, (module) => {
  emit('cancelEdit')
  if (module === 'environments') environmentView.value = route.query.env ? 'detail' : 'list'
})

watch(() => route.query.env, (environmentName) => {
  if (activeModule.value === 'environments') {
    environmentView.value = environmentName ? 'detail' : 'list'
  }
})

function openEnvironment(name: string) {
  emit('cancelEdit')
  emit('selectEnvironment', name)
  environmentView.value = 'detail'
}

function selectEnvironment(name: string) {
  emit('cancelEdit')
  emit('selectEnvironment', name)
}

function showEnvironmentList() {
  emit('cancelEdit')
  environmentView.value = 'list'
  router.replace({
    name: 'service-settings',
    params: route.params,
    query: { tab: 'environments' },
  })
}

async function removeCurrentEnvironment() {
  if (props.readOnly) return
  const confirmed = await confirm({
    title: `删除“${props.environmentName}”环境配置？`,
    description: '删除后，该服务在此环境中的配置和运行实例将不可用。',
    confirmText: '删除环境',
    tone: 'danger',
  })
  if (!confirmed) return
  environmentView.value = 'list'
  emit('deleteEnvironment')
}
</script>

<template>
  <div
    v-if="initialLoading || (service && environmentService)"
    ref="rootEl"
    class="settings-config-content"
    :class="{ 'config-read-only': readOnly || initialLoading }"
    :aria-busy="initialLoading"
  >
    <aside class="settings-module-sidebar" aria-label="Settings modules">
      <button
        v-for="module in settingModules"
        :key="module.key"
        type="button"
        class="settings-module-nav-item"
        :class="{ 'is-active': activeModule === module.key }"
        :aria-current="activeModule === module.key ? 'page' : undefined"
        :disabled="initialLoading"
        @click="selectModule(module.key)"
      >
        {{ module.label }}
      </button>
    </aside>

    <div class="settings-module-panel">
      <ServiceSettingsLoadingState
        v-if="initialLoading"
        :module="activeModule"
        :environment-name="environmentName"
        :environment-detail="environmentView === 'detail'"
      />
      <template v-else-if="service && environmentService">
      <section
        v-show="activeModule === 'general'"
        class="config-group"
        data-settings-module="general"
      >
        <div class="config-group-head">
          <div class="config-group-head-copy">
            <h3>General</h3>
            <p>服务名称、镜像仓库与基础容器名</p>
          </div>
        </div>
        <BasicInfoSection
          :service="service"
          :environment-service="environmentService"
          :editing="editingSection === 'basic'"
          :saving="saving"
          :form="configForm"
          @edit="emit('startEdit', 'basic')"
          @cancel="emit('cancelEdit')"
          @save="emit('save')"
        />
      </section>

      <section
        v-show="activeModule === 'environments'"
        class="config-group"
        data-settings-module="environments"
      >
        <template v-if="environmentView === 'list'">
          <div class="config-group-head">
            <div class="config-group-head-copy">
              <h3>Environments</h3>
              <p>环境用于隔离服务在不同部署阶段的运行配置。</p>
            </div>
            <ElButton
              class="environment-create-button"
              :disabled="!availableProjectEnvironments.length"
              @click="openCreateEnvironmentDialog"
            >
              <Plus :size="15" />
              Create Environment
            </ElButton>
          </div>

          <div class="environment-management">
            <div class="environment-table-head environment-table-grid">
              <span>Name</span>
              <span>Running Machine</span>
              <span>Container</span>
              <span />
            </div>
            <div v-if="serviceEnvironments.length" class="environment-table-body">
              <button
                v-for="environment in sortedServiceEnvironments"
                :key="environment.environment_name"
                type="button"
                class="environment-table-row environment-table-grid"
                @click="openEnvironment(environment.environment_name)"
              >
                <span class="environment-name-cell">
                  <span class="environment-name-copy">
                    <span>
                      <UiEnvironmentBadge :name="environment.environment_name" />
                      <ElTag
                        v-if="environment.environment_name === 'production'"
                        size="small"
                        type="info"
                      >
                        默认
                      </ElTag>
                    </span>
                    <small v-if="environment.remark">{{ environment.remark }}</small>
                  </span>
                </span>
                <span class="environment-table-value">
                  {{ agents.find(agent => agent.device_id === environment.agent_id)?.remark || environment.agent_id || '-' }}
                </span>
                <code class="environment-table-value">{{ environment.container_name || '-' }}</code>
                <ChevronRight class="environment-row-arrow" :size="17" />
              </button>
            </div>
            <div v-else class="environment-list-empty">
              <Layers3 :size="22" />
              <strong>暂无环境</strong>
              <span>创建环境后，可以为它配置独立的运行参数。</span>
            </div>
          </div>
        </template>

        <template v-else>
          <div class="environment-detail-toolbar">
            <button type="button" class="environment-back-button" @click="showEnvironmentList">
              <ArrowLeft :size="16" />
              All Environments
            </button>
            <span class="environment-toolbar-divider">/</span>
            <ElSelect
              class="environment-detail-select"
              :model-value="environmentName"
              aria-label="选择环境"
              @update:model-value="selectEnvironment"
            >
              <ElOption
                v-for="environment in sortedServiceEnvironments"
                :key="environment.environment_name"
                :label="environment.environment_name"
                :value="environment.environment_name"
              />
            </ElSelect>
          </div>

          <div class="config-group-head">
            <div class="config-group-head-copy">
              <h3>{{ environmentName }}</h3>
              <p>{{ selectedEnvironment?.remark || `当前服务在 ${environmentName} 环境中的运行配置。` }}</p>
            </div>
            <ElButton
              v-if="environmentName !== 'production'"
              class="environment-delete-button"
              type="danger"
              plain
              @click="removeCurrentEnvironment"
            >
              删除当前环境
            </ElButton>
          </div>

          <EnvironmentBasicSection
            :service="environmentService"
            :agents="agents"
            :editing="editingSection === 'environment-basic'"
            :saving="saving"
            :form="configForm"
            @edit="emit('startEdit', 'environment-basic')"
            @cancel="emit('cancelEdit')"
            @save="emit('save')"
          />
          <BranchTrackingSection
            v-if="service && selectedEnvironment"
            :service="service"
            :environment="selectedEnvironment"
            :editing="editingSection === 'branch-tracking'"
            :saving="saving"
            :form="configForm"
            @edit="emit('startEdit', 'branch-tracking')"
            @cancel="emit('cancelEdit')"
            @save="emit('save')"
          />
          <PortsSection
            :service="environmentService"
            :environment-name="environmentName"
            :editing="editingSection === 'ports'"
            :saving="saving"
            :form="configForm"
            @edit="emit('startEdit', 'ports')"
            @cancel="emit('cancelEdit')"
            @save="emit('save')"
            @add-port="emit('addPort')"
            @delete-port="emit('deletePort', $event)"
          />
          <EnvSection
            :service="environmentService"
            :environment-name="environmentName"
            :editing="editingSection === 'env'"
            :saving="saving"
            :form="configForm"
            @edit="emit('startEdit', 'env')"
            @cancel="emit('cancelEdit')"
            @save="emit('save')"
            @add-env="emit('addEnv')"
            @add-env-values="emit('addEnvValues', $event)"
            @remove-env="emit('removeEnv', $event)"
            @delete-env="emit('deleteEnv', $event)"
          />
          <VolumesSection
            :service="environmentService"
            :editing="editingSection === 'volumes'"
            :saving="saving"
            :form="configForm"
            @edit="emit('startEdit', 'volumes')"
            @cancel="emit('cancelEdit')"
            @save="emit('save')"
            @add-volume="emit('addVolume')"
            @remove-volume="emit('removeVolume', $event)"
          />
        </template>
      </section>

      <section
        v-show="activeModule === 'network'"
        class="config-group"
        data-settings-module="network"
      >
        <div class="config-group-head">
          <div class="config-group-head-copy">
            <h3>Network</h3>
            <p>选择服务需要加入的逻辑网络。配置一次后，会自动应用到当前及未来的所有环境。</p>
          </div>
          <span class="network-module-count">{{ service.networks.length }} 条连接</span>
        </div>

        <div class="network-global-scope">
          <span class="network-global-scope-icon"><Layers3 :size="17" /></span>
          <div>
            <strong>所有环境</strong>
            <span>production、dev 以及之后创建的环境都会自动加入对应的网络实例。</span>
          </div>
        </div>

        <NetworkSection
          :service="service"
          :networks="networks"
          :editing="editingSection === 'network'"
          :saving="saving"
          :form="configForm"
          @edit="emit('startEdit', 'network')"
          @cancel="emit('cancelEdit')"
          @save="emit('save')"
        />
      </section>

      <section
        v-show="activeModule === 'health-check'"
        class="config-group"
        data-settings-module="health-check"
      >
        <div class="config-group-head">
          <div class="config-group-head-copy">
            <h3>Health Check</h3>
            <p>配置服务级容器可用性检测</p>
          </div>
        </div>
        <HealthCheckSection
          :service="service"
          :editing="editingSection === 'health'"
          :saving="saving"
          :form="configForm"
          @edit="emit('startEdit', 'health')"
          @cancel="emit('cancelEdit')"
          @save="emit('save')"
        />
      </section>

      <section
        v-show="activeModule === 'build-and-deployment'"
        class="config-group"
        data-settings-module="build-and-deployment"
      >
        <div class="config-group-head">
          <div class="config-group-head-copy">
            <h3>Build and Deployment</h3>
            <p>构建和部署相关设置</p>
          </div>
        </div>
        <template v-if="service.build.enabled">
          <BuildMachineSection
            :service="service"
            :agents="agents"
            :editing="editingSection === 'build-machine'"
            :saving="saving"
            :form="configForm"
            @edit="emit('startEdit', 'build-machine')"
            @cancel="emit('cancelEdit')"
            @save="emit('save')"
          />
          <GitRepositorySection
            :service="service"
            :editing="editingSection === 'git-repository'"
            :saving="saving"
            :form="configForm"
            @edit="emit('startEdit', 'git-repository')"
            @cancel="emit('cancelEdit')"
            @save="emit('save')"
          />
          <BuildSettingsSection
            :service="service"
            :editing="editingSection === 'build-settings'"
            :saving="saving"
            :form="configForm"
            @edit="emit('startEdit', 'build-settings')"
            @cancel="emit('cancelEdit')"
            @save="emit('save')"
          />
        </template>
        <BuildEnabledSection
          :service="service"
          :editing="editingSection === 'build-enabled'"
          :saving="saving"
          :form="configForm"
          @edit="emit('startEdit', 'build-enabled')"
          @cancel="emit('cancelEdit')"
          @save="emit('save')"
        />
      </section>
      </template>
    </div>

    <UiModal
      v-model:open="createEnvironmentVisible"
      title="创建预发布环境"
      size="lg"
      description="为当前服务添加一个项目已有的预发布环境，并配置运行机器。"
      :dirty="createEnvironmentDirty"
      confirm-text="创建环境"
      :confirm-disabled="!canCreateEnvironment"
      @confirm="createEnvironment"
    >
      <div class="environment-create-dialog">
        <p class="environment-create-intro">
          为当前服务添加一个项目已有的预发布环境，并配置它的运行机器。
        </p>

        <label class="environment-create-label">Environment Name</label>
        <div class="environment-create-select-row">
          <span class="environment-create-select-icon"><Layers3 :size="18" /></span>
          <ElSelect
            v-model="selectedProjectEnvironmentName"
            class="environment-create-select"
            placeholder="选择项目环境"
          >
            <ElOption
              v-for="environment in availableProjectEnvironments"
              :key="environment.id"
              :label="environment.name"
              :value="environment.name"
            />
          </ElSelect>
        </div>

        <div class="environment-create-options">
          <div class="environment-create-option">
            <span class="environment-create-option-icon"><Copy :size="18" /></span>
            <div class="environment-create-option-copy">
              <strong>Import Variables</strong>
              <span>从当前服务的另一个环境导入环境变量。</span>
            </div>
            <ElSwitch
              v-model="importVariablesEnabled"
              :disabled="!importSourceEnvironments.length"
            />
          </div>
          <div v-if="importVariablesEnabled" class="environment-create-option-select">
            <ElSelect
              v-model="importVariablesFromEnvironmentName"
              placeholder="选择源环境"
            >
              <ElOption
                v-for="sourceEnvironment in importSourceEnvironments"
                :key="sourceEnvironment.id"
                :label="sourceEnvironment.environment_name"
                :value="sourceEnvironment.environment_name"
              />
            </ElSelect>
          </div>

          <div class="environment-create-option environment-agent-option">
            <span class="environment-create-option-icon"><Server :size="18" /></span>
            <div class="environment-create-option-copy">
              <strong>Running Machine</strong>
              <span>选择负责运行该环境容器的机器。</span>
            </div>
          </div>
          <div class="environment-create-option-select">
            <ElSelect
              v-model="selectedEnvironmentAgentId"
              filterable
              placeholder="选择运行机器"
            >
              <ElOption
                v-for="agent in agents"
                :key="agent.device_id"
                :label="agent.remark || agent.device_id"
                :value="agent.device_id"
              />
            </ElSelect>
          </div>
        </div>
      </div>
    </UiModal>
  </div>
</template>

<style scoped>
.settings-config-content {
  position: relative;
  display: grid;
  min-height: 100%;
  grid-template-columns: 220px minmax(0, 1fr);
  align-items: start;
  gap: 32px;
  width: 100%;
}

.settings-config-content::before {
  position: absolute;
  top: 0;
  bottom: 0;
  left: 224px;
  width: 1px;
  background: #e4e4e7;
  content: '';
}

.settings-module-sidebar {
  position: sticky;
  top: 8px;
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 6px;
  padding: 4px 16px 4px 0;
}

.settings-module-nav-item {
  display: flex;
  overflow: hidden;
  width: 100%;
  min-height: 32px;
  align-items: center;
  padding: 6px 12px;
  font: inherit;
  font-size: 14px;
  color: #52525b;
  text-align: left;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
  background: transparent;
  border: 0;
  border-radius: 6px;
}

.settings-module-nav-item:hover {
  color: #18181b;
  background: #ededed;
}

.settings-module-nav-item:disabled {
  cursor: default;
}

.settings-module-nav-item.is-active {
  color: #18181b;
  font-weight: 500;
  background: #ededed;
}

.settings-module-panel {
  width: 100%;
  min-width: 0;
  max-width: 900px;
  margin: 0 auto;
}

.config-group {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.config-group-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 2px 0 4px;
}

.config-group-head-copy {
  min-width: 0;
}

.config-group-head h3 {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
  color: #18181b;
  letter-spacing: -0.02em;
}

.config-group-head p {
  margin: 6px 0 0;
  font-size: 13px;
  line-height: 1.5;
  color: #71717a;
}

.config-group-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
}

.network-module-count {
  flex: 0 0 auto;
  padding: 6px 10px;
  color: #2563eb;
  font-size: 12px;
  font-weight: 600;
  background: #eff6ff;
  border: 1px solid #dbeafe;
  border-radius: 999px;
}

.network-global-scope {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 13px 15px;
  color: #1e3a8a;
  background: linear-gradient(135deg, #eff6ff, #f8fbff);
  border: 1px solid #dbeafe;
  border-radius: 10px;
}

.network-global-scope-icon {
  display: grid;
  flex: 0 0 auto;
  width: 36px;
  height: 36px;
  color: #2563eb;
  background: #fff;
  border: 1px solid #bfdbfe;
  border-radius: 9px;
  box-shadow: 0 4px 10px rgb(37 99 235 / 8%);
  place-items: center;
}

.network-global-scope > div {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 3px;
}

.network-global-scope strong {
  color: #1e3a8a;
  font-size: 13px;
}

.network-global-scope span {
  color: #64748b;
  font-size: 11px;
  line-height: 1.45;
}

.network-global-scope-icon svg {
  flex: 0 0 auto;
}

.settings-config-content :deep(.el-button) {
  min-height: 32px;
  border-radius: 8px;
}

.settings-config-content :deep(.el-input__wrapper),
.settings-config-content :deep(.el-select__wrapper),
.settings-config-content :deep(.el-input-number) {
  border-radius: 8px;
  box-shadow: 0 0 0 1px #e4e4e7 inset;
}

.settings-config-content :deep(.el-input__wrapper:hover),
.settings-config-content :deep(.el-select__wrapper:hover),
.settings-config-content :deep(.el-input-number:hover) {
  box-shadow: 0 0 0 1px #d4d4d8 inset;
}

.settings-config-content :deep(.environment-create-button.el-button) {
  min-height: 38px;
  padding: 0 16px;
  color: #fff;
  background: #18181b;
  border-color: #18181b;
  border-radius: 9px;
  box-shadow: 0 1px 2px rgb(0 0 0 / 8%);
}

.settings-config-content :deep(.environment-create-button.el-button:hover),
.settings-config-content :deep(.environment-create-button.el-button:focus) {
  color: #fff;
  background: #27272a;
  border-color: #27272a;
}

.settings-config-content :deep(.environment-create-button.el-button.is-disabled) {
  color: #a1a1aa;
  background: #f4f4f5;
  border-color: #e4e4e7;
  box-shadow: none;
}

.environment-management {
  box-sizing: border-box;
}

.environment-table-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.05fr) minmax(140px, .8fr) minmax(170px, 1fr) 24px;
  column-gap: 20px;
  align-items: center;
}

.environment-table-head {
  padding: 0 16px 10px;
  font-size: 12px;
  font-weight: 500;
  color: #71717a;
}

.environment-table-body {
  overflow: hidden;
  background: #fff;
  border: 1px solid #e4e4e7;
  border-radius: 10px;
}

.environment-table-row {
  width: 100%;
  min-height: 74px;
  box-sizing: border-box;
  padding: 14px 16px;
  font: inherit;
  color: #27272a;
  text-align: left;
  cursor: pointer;
  background: #fff;
  border: 0;
}

.environment-table-row + .environment-table-row {
  border-top: 1px solid #eaeaea;
}

.environment-table-row:hover,
.environment-table-row:focus-visible {
  background: #fafafa;
  outline: none;
}

.environment-name-cell,
.environment-name-copy,
.environment-name-copy > span {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 8px;
}

.environment-name-copy {
  align-items: flex-start;
  flex-direction: column;
  gap: 3px;
}

.environment-name-copy small {
  overflow: hidden;
  max-width: 100%;
  font-size: 11px;
  color: #71717a;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.environment-table-value {
  overflow: hidden;
  min-width: 0;
  font-size: 13px;
  color: #52525b;
  text-overflow: ellipsis;
  white-space: nowrap;
}

code.environment-table-value {
  font-family: "Geist Mono", ui-monospace, monospace;
  font-size: 12px;
}

.environment-row-arrow {
  color: #a1a1aa;
}

.environment-list-empty {
  display: flex;
  min-height: 180px;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: 8px;
  color: #71717a;
  background: #fff;
  border: 1px dashed #d4d4d8;
  border-radius: 10px;
}

.environment-list-empty strong {
  font-size: 14px;
  color: #27272a;
}

.environment-list-empty span {
  font-size: 12px;
}

.environment-detail-toolbar {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 0 0 8px;
}

.environment-back-button {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 0;
  font: inherit;
  font-size: 13px;
  color: #52525b;
  cursor: pointer;
  background: transparent;
  border: 0;
}

.environment-back-button:hover {
  color: #18181b;
}

.environment-toolbar-divider {
  font-size: 24px;
  font-weight: 300;
  color: #d4d4d8;
}

.environment-detail-select {
  width: min(320px, 55%);
}

.settings-config-content :deep(.environment-delete-button) {
  flex: 0 0 auto;
}

.environment-create-dialog {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.environment-create-intro {
  max-width: 520px;
  margin: -4px 0 20px;
  font-size: 14px;
  line-height: 1.55;
  color: #52525b;
}

.environment-create-label {
  font-size: 13px;
  font-weight: 500;
  color: #27272a;
}

.environment-create-select-row {
  display: grid;
  grid-template-columns: 46px minmax(0, 1fr);
  min-height: 44px;
  overflow: hidden;
  border: 1px solid #e4e4e7;
  border-radius: 9px;
}

.environment-create-select-icon,
.environment-create-option-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: #71717a;
}

.environment-create-select-icon {
  background: #fafafa;
  border-right: 1px solid #e4e4e7;
}

.environment-create-select {
  width: 100%;
}

.environment-create-select-row :deep(.el-select__wrapper) {
  min-height: 44px;
  border-radius: 0;
  box-shadow: none !important;
}

.environment-create-options {
  overflow: hidden;
  margin-top: 10px;
  border: 1px solid #e4e4e7;
  border-radius: 10px;
}

.environment-create-option {
  display: grid;
  grid-template-columns: 36px minmax(0, 1fr) auto;
  gap: 10px;
  align-items: center;
  padding: 16px;
}

.environment-create-option-copy {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 4px;
}

.environment-create-option-copy strong {
  font-size: 14px;
  font-weight: 500;
  color: #27272a;
}

.environment-create-option-copy span {
  font-size: 12px;
  line-height: 1.45;
  color: #71717a;
}

.environment-create-option-select {
  padding: 0 16px 16px 62px;
}

.environment-create-option-select :deep(.el-select) {
  width: 100%;
}

.environment-agent-option {
  border-top: 1px solid #eaeaea;
}

.config-read-only :deep(.el-button),
.config-read-only :deep(.ui-button),
.config-read-only :deep(.ui-menu-trigger),
.config-read-only :deep(.ui-settings-section__actions) {
  display: none;
}

@media (max-width: 1024px) {
  .settings-config-content {
    grid-template-columns: 180px minmax(0, 1fr);
    gap: 16px;
  }

  .settings-config-content::before {
    left: 184px;
  }
}

@media (max-width: 640px) {
  .settings-config-content {
    grid-template-columns: 1fr;
  }

  .settings-config-content::before {
    display: none;
  }

  .settings-module-sidebar {
    position: static;
    display: grid;
    grid-template-columns: 1fr;
    padding: 0 0 12px;
    border-bottom: 1px solid #e4e4e7;
  }

  .settings-module-nav-item {
    min-height: 40px;
  }

  .config-group-head {
    align-items: stretch;
    flex-direction: column;
  }

  .environment-table-head {
    display: none;
  }

  .environment-table-grid {
    grid-template-columns: minmax(0, 1fr) 20px;
    gap: 12px;
  }

  .environment-table-value {
    display: none;
  }

  .environment-detail-toolbar {
    align-items: stretch;
    flex-direction: column;
  }

  .environment-toolbar-divider {
    display: none;
  }

  .environment-detail-select {
    width: 100%;
  }
}
</style>
