<script setup lang="ts">
import { computed, ref } from 'vue'
import type { DockerService, ServiceEnvironment } from '@/entities/service'
import type { ProjectNetwork } from '@/entities/project-network'
import type { ProjectEnvironment } from '@/entities/project'
import type { AgentInfo } from '@/entities/agent'
import { ElButton, ElDialog, ElOption, ElPopconfirm, ElSelect, ElSwitch, ElTag } from 'element-plus'
import { ArrowLeft, ChevronRight, CircleArrowUp, Copy, Layers3, Network, Plus, Server } from 'lucide-vue-next'
import BasicInfoSection from '@/features/services/config/ui/BasicInfoSection.vue'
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
import type {
  EnvRowInput,
  ServiceCreateForm,
  ServiceConfigSectionKey,
} from '@/features/services/config/model/serviceConfigForm'

const props = defineProps<{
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
}>()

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
const environmentView = ref<'list' | 'detail'>('list')
const activeModule = ref<'general' | 'environment' | 'network' | 'health-check' | 'build-and-deployment'>('general')

const settingModules = [
  {
    key: 'general',
    label: 'General',
    description: '基础信息与通用服务设置',
  },
  {
    key: 'environment',
    label: 'Environment',
    description: '项目环境与当前环境配置',
  },
  {
    key: 'network',
    label: '网络',
    description: '服务间 Docker 通信',
  },
  {
    key: 'health-check',
    label: '健康检查',
    description: '容器可用性检测',
  },
  {
    key: 'build-and-deployment',
    label: 'Build and Deployment',
    description: '构建、镜像与部署触发设置',
  },
] as const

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

function createEnvironment() {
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
  selectedProjectEnvironmentName.value = availableProjectEnvironments.value[0]?.name ?? ''
  selectedEnvironmentAgentId.value = selectedEnvironment.value?.agent_id || props.agents[0]?.device_id || ''
  importVariablesEnabled.value = false
  importVariablesFromEnvironmentName.value = importSourceEnvironments.value[0]?.environment_name ?? ''
  createEnvironmentVisible.value = true
}

function selectModule(module: typeof settingModules[number]['key']) {
  activeModule.value = module
  if (module === 'environment') {
    environmentView.value = 'list'
    emit('cancelEdit')
  }
}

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
}

function removeCurrentEnvironment() {
  environmentView.value = 'list'
  emit('deleteEnvironment')
}
</script>

<template>
  <div v-if="service && environmentService" class="settings-config-content">
    <aside class="config-module-sidebar" aria-label="Settings modules">
      <button
        v-for="module in settingModules"
        :key="module.key"
        type="button"
        class="config-module-nav-item"
        :class="{ 'is-active': activeModule === module.key }"
        @click="selectModule(module.key)"
      >
        <strong>{{ module.label }}</strong>
        <span>{{ module.description }}</span>
      </button>
    </aside>

    <div class="config-module-panel">
      <section
        v-show="activeModule === 'general'"
        class="config-group"
        data-settings-module="general"
      >
        <div class="config-group-head">
          <h3>General</h3>
          <span>服务名称与镜像仓库</span>
        </div>
        <BasicInfoSection
          :service="service"
          :editing="editingSection === 'basic'"
          :saving="saving"
          :form="configForm"
          @edit="emit('startEdit', 'basic')"
          @cancel="emit('cancelEdit')"
          @save="emit('save')"
        />
      </section>

      <section
        v-show="activeModule === 'environment'"
        class="config-group"
        data-settings-module="environment"
      >
        <template v-if="environmentView === 'list'">
          <div class="environment-list-heading">
            <div>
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
              <span>Running Agent</span>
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
                  <span
                    class="environment-row-icon"
                    :class="{ 'is-production': environment.environment_name === 'production' }"
                  >
                    <CircleArrowUp v-if="environment.environment_name === 'production'" :size="18" />
                    <Layers3 v-else :size="16" />
                  </span>
                  <span class="environment-name-copy">
                    <span>
                      <strong>{{ environment.environment_name }}</strong>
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

          <div class="environment-detail-heading">
            <div>
              <h3>{{ environmentName }}</h3>
              <p>{{ selectedEnvironment?.remark || `当前服务在 ${environmentName} 环境中的运行配置。` }}</p>
            </div>
              <ElPopconfirm
                v-if="environmentName !== 'production'"
                title="删除当前环境配置？"
              confirm-button-text="删除"
              cancel-button-text="取消"
              @confirm="removeCurrentEnvironment"
            >
              <template #reference>
                <ElButton class="environment-delete-button" type="danger" plain>删除当前环境</ElButton>
              </template>
            </ElPopconfirm>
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
        <div class="network-module-heading">
          <div>
            <span class="network-module-eyebrow"><Network :size="14" /> Project Network</span>
            <h3>网络</h3>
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
          <h3>健康检查</h3>
          <span>配置服务级容器可用性检测</span>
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
          <h3>Build and Deployment</h3>
          <span>构建和部署相关设置</span>
        </div>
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
      </section>
    </div>

    <ElDialog
      v-model="createEnvironmentVisible"
      class="environment-create-modal"
      title="Create Pre-production Environment"
      width="620px"
      :close-on-click-modal="false"
    >
      <div class="environment-create-dialog">
        <p class="environment-create-intro">
          为当前服务添加一个项目已有的预发布环境，并配置它的运行 Agent。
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
              <strong>Running Agent</strong>
              <span>选择负责运行该环境容器的 Agent。</span>
            </div>
          </div>
          <div class="environment-create-option-select">
            <ElSelect
              v-model="selectedEnvironmentAgentId"
              filterable
              placeholder="选择运行 Agent"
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
      <template #footer>
        <ElButton @click="createEnvironmentVisible = false">取消</ElButton>
        <ElButton
          class="environment-dialog-submit"
          :disabled="!canCreateEnvironment"
          @click="createEnvironment"
        >
          Create Environment
        </ElButton>
      </template>
    </ElDialog>
  </div>
</template>

<style scoped>
.settings-config-content {
  display: grid;
  grid-template-columns: 220px minmax(0, 1fr);
  align-items: start;
  gap: 28px;
  width: min(1180px, 100%);
  margin: 0 auto;
}

.config-module-sidebar {
  position: sticky;
  top: 8px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  padding: 4px 16px 4px 0;
}

.config-module-nav-item {
  display: flex;
  width: 100%;
  min-height: 52px;
  flex-direction: column;
  gap: 4px;
  align-items: flex-start;
  justify-content: center;
  padding: 9px 12px;
  font: inherit;
  color: #334155;
  text-align: left;
  cursor: pointer;
  background: transparent;
  border: 0;
  border-radius: 9px;
}

.config-module-nav-item strong {
  font-size: 13px;
  line-height: 1.2;
  color: inherit;
}

.config-module-nav-item span {
  overflow: hidden;
  max-width: 100%;
  font-size: 12px;
  line-height: 1.3;
  color: #64748b;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.config-module-nav-item:hover,
.config-module-nav-item.is-active {
  color: #18181b;
  background: #ededed;
}

.config-module-nav-item.is-active strong {
  font-weight: 700;
}

.config-module-panel {
  min-width: 0;
  max-width: 900px;
}

.config-group {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.config-group-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  padding: 2px 0 4px;
}

.config-group-head h3 {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
  color: #18181b;
  letter-spacing: -0.02em;
}

.config-group-head span {
  font-size: 13px;
  color: #71717a;
}

.config-group-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
}

.network-module-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 24px;
  padding: 2px 0 4px;
}

.network-module-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  margin-bottom: 9px;
  color: #2563eb;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: .08em;
  text-transform: uppercase;
}

.network-module-heading h3 {
  margin: 0;
  color: #18181b;
  font-size: 28px;
  font-weight: 600;
  line-height: 1.2;
  letter-spacing: -.035em;
}

.network-module-heading p {
  max-width: 620px;
  margin: 9px 0 0;
  color: #52525b;
  font-size: 14px;
  line-height: 1.55;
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

.environment-list-heading,
.environment-detail-heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 24px;
  padding: 2px 0 12px;
}

.environment-list-heading h3,
.environment-detail-heading h3 {
  margin: 0;
  font-size: 28px;
  font-weight: 600;
  line-height: 1.2;
  color: #18181b;
  letter-spacing: -0.035em;
}

.environment-list-heading p,
.environment-detail-heading p {
  margin: 9px 0 0;
  font-size: 14px;
  line-height: 1.55;
  color: #52525b;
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

.environment-row-icon {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  color: #52525b;
  border: 1px solid #e4e4e7;
  border-radius: 50%;
}

.environment-row-icon.is-production {
  color: #18181b;
  border-color: #a1a1aa;
}

.environment-name-copy {
  align-items: flex-start;
  flex-direction: column;
  gap: 3px;
}

.environment-name-copy strong {
  overflow: hidden;
  font-size: 14px;
  font-weight: 600;
  color: #27272a;
  text-overflow: ellipsis;
  white-space: nowrap;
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

.environment-detail-heading {
  align-items: center;
  padding-bottom: 16px;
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

.environment-dialog-submit {
  color: #fff !important;
  background: #18181b !important;
  border-color: #18181b !important;
  border-radius: 8px !important;
}

.environment-dialog-submit.is-disabled {
  color: #a1a1aa !important;
  background: #f4f4f5 !important;
  border-color: #e4e4e7 !important;
}

:global(.environment-create-modal) {
  overflow: hidden;
  border-radius: 12px;
}

:global(.environment-create-modal .el-dialog__header) {
  padding: 24px 26px 8px;
}

:global(.environment-create-modal .el-dialog__title) {
  font-size: 24px;
  font-weight: 600;
  color: #18181b;
  letter-spacing: -0.025em;
}

:global(.environment-create-modal .el-dialog__body) {
  padding: 16px 26px 26px;
}

:global(.environment-create-modal .el-dialog__footer) {
  padding: 16px 26px;
  background: #fafafa;
  border-top: 1px solid #eaeaea;
}

@media (max-width: 1024px) {
  .settings-config-content {
    grid-template-columns: 180px minmax(0, 1fr);
    gap: 16px;
  }
}

@media (max-width: 640px) {
  .settings-config-content {
    grid-template-columns: 1fr;
  }

  .config-module-sidebar {
    position: static;
    display: grid;
    grid-template-columns: 1fr;
    padding: 0 0 12px;
    border-right: 0;
    border-bottom: 1px solid #e4e4e7;
  }

  .config-module-nav-item {
    min-height: 48px;
  }

  .config-group-head,
  .environment-list-heading,
  .environment-detail-heading {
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
