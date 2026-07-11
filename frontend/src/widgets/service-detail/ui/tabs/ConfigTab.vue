<script setup lang="ts">
import { computed, ref } from 'vue'
import type { DockerService, ServiceEnvironment } from '@/entities/service'
import type { ProjectNetwork } from '@/entities/project-network'
import type { ProjectEnvironment } from '@/entities/project'
import type { AgentInfo } from '@/entities/agent'
import { ElButton, ElInput, ElOption, ElPopconfirm, ElSelect, ElTag } from 'element-plus'
import BasicInfoSection from '@/features/services/config/ui/BasicInfoSection.vue'
import BuildSection from '@/features/services/config/ui/BuildSection.vue'
import EnvironmentBasicSection from '@/features/services/config/ui/EnvironmentBasicSection.vue'
import EnvSection from '@/features/services/config/ui/EnvSection.vue'
import HealthCheckSection from '@/features/services/config/ui/HealthCheckSection.vue'
import NetworkSection from '@/features/services/config/ui/NetworkSection.vue'
import PortsSection from '@/features/services/config/ui/PortsSection.vue'
import RuntimeSection from '@/features/services/config/ui/RuntimeSection.vue'
import VolumesSection from '@/features/services/config/ui/VolumesSection.vue'
import type { ServiceConfigForm } from '@/features/services/config/model/serviceConfigForm'

const props = defineProps<{
  service: DockerService | null
  environmentService: DockerService | null
  environmentName: string
  enabledEnvironments: ServiceEnvironment[]
  projectEnvironments: ProjectEnvironment[]
  agents: AgentInfo[]
  networks: ProjectNetwork[]
  editingSection: string
  saving: boolean
  configForm: ServiceConfigForm
}>()

const emit = defineEmits<{
  startEdit: [section: string]
  cancelEdit: []
  save: []
  addPort: []
  removePort: [id: number]
  addEnv: []
  removeEnv: [id: number]
  addVolume: []
  removeVolume: [id: number]
  enableEnvironment: [name: string]
  createEnvironment: [name: string]
  deleteEnvironment: []
  selectEnvironment: [name: string]
}>()

const newEnvironmentName = ref('')
const activeModule = ref<'general' | 'environment' | 'build-and-deployment'>('general')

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
    key: 'build-and-deployment',
    label: 'Build and Deployment',
    description: '构建、镜像与部署触发设置',
  },
] as const

const enabledEnvironmentNameSet = computed(() => {
  return new Set(props.service?.environments.filter((environment) => environment.enabled).map((environment) => environment.environment_name) ?? [])
})

function createEnvironment() {
  const name = newEnvironmentName.value.trim()
  if (!name) return
  emit('createEnvironment', name)
  newEnvironmentName.value = ''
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
        @click="activeModule = module.key"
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
          <span>无法归入构建或环境的服务设置</span>
        </div>
        <BasicInfoSection
          :service="service"
          :agents="agents"
          :editing="editingSection === 'basic'"
          :saving="saving"
          :form="configForm"
          @edit="emit('startEdit', 'basic')"
          @cancel="emit('cancelEdit')"
          @save="emit('save')"
        />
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
        v-show="activeModule === 'environment'"
        class="config-group"
        data-settings-module="environment"
      >
        <div class="config-group-head">
          <h3>Environment</h3>
          <div class="config-group-actions">
            <span>当前环境</span>
            <ElSelect
              :model-value="environmentName"
              size="small"
              style="width: 140px"
              @update:model-value="emit('selectEnvironment', $event)"
            >
              <ElOption
                v-for="environment in enabledEnvironments"
                :key="environment.environment_name"
                :label="environment.environment_name"
                :value="environment.environment_name"
              />
            </ElSelect>
          </div>
        </div>
        <section class="environment-management">
          <div class="environment-management__head">
            <div>
              <strong>服务环境</strong>
              <span>项目已有环境</span>
            </div>
            <div class="environment-management__create">
              <ElInput
                v-model="newEnvironmentName"
                size="small"
                placeholder="添加新环境"
                @keydown.enter="createEnvironment"
              />
              <ElButton size="small" type="primary" :disabled="!newEnvironmentName.trim()" @click="createEnvironment">
                添加新环境
              </ElButton>
            </div>
          </div>
          <div class="environment-management__list">
            <div
              v-for="environment in projectEnvironments"
              :key="environment.name"
              class="environment-management__item"
            >
              <div>
                <strong>{{ environment.name }}</strong>
                <ElTag v-if="environment.is_default" size="small" type="info">默认</ElTag>
                <ElTag v-if="enabledEnvironmentNameSet.has(environment.name)" size="small" type="success">已启用</ElTag>
              </div>
              <ElButton
                v-if="!enabledEnvironmentNameSet.has(environment.name)"
                size="small"
                type="primary"
                link
                @click="emit('enableEnvironment', environment.name)"
              >
                启用环境
              </ElButton>
            </div>
            <div v-if="!projectEnvironments.length" class="empty-state">暂无项目环境</div>
          </div>
        </section>
        <div class="config-group-head">
          <h3>当前环境配置</h3>
          <div class="config-group-actions">
            <span>{{ environmentName }}</span>
            <ElPopconfirm
              title="删除当前环境配置？"
              confirm-button-text="删除"
              cancel-button-text="取消"
              @confirm="emit('deleteEnvironment')"
            >
              <template #reference>
                <ElButton size="small" type="danger" plain>删除当前环境</ElButton>
              </template>
            </ElPopconfirm>
          </div>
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
        <NetworkSection
          :service="environmentService"
          :networks="networks"
          :editing="editingSection === 'network'"
          :saving="saving"
          :form="configForm"
          @edit="emit('startEdit', 'network')"
          @cancel="emit('cancelEdit')"
          @save="emit('save')"
        />
        <RuntimeSection
          :service="environmentService"
          :editing="editingSection === 'runtime'"
          :saving="saving"
          :form="configForm"
          @edit="emit('startEdit', 'runtime')"
          @cancel="emit('cancelEdit')"
          @save="emit('save')"
        />
        <PortsSection
          :service="environmentService"
          :editing="editingSection === 'ports'"
          :saving="saving"
          :form="configForm"
          @edit="emit('startEdit', 'ports')"
          @cancel="emit('cancelEdit')"
          @save="emit('save')"
          @add-port="emit('addPort')"
          @remove-port="emit('removePort', $event)"
        />
        <EnvSection
          :service="environmentService"
          :editing="editingSection === 'env'"
          :saving="saving"
          :form="configForm"
          @edit="emit('startEdit', 'env')"
          @cancel="emit('cancelEdit')"
          @save="emit('save')"
          @add-env="emit('addEnv')"
          @remove-env="emit('removeEnv', $event)"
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
        <BuildSection
          :service="service"
          :agents="agents"
          :editing="editingSection === 'build'"
          :saving="saving"
          :form="configForm"
          @edit="emit('startEdit', 'build')"
          @cancel="emit('cancelEdit')"
          @save="emit('save')"
        />
      </section>
    </div>
  </div>
</template>

<style scoped>
.settings-config-content {
  display: grid;
  grid-template-columns: 220px minmax(0, 1fr);
  align-items: start;
  gap: 20px;
}

.config-module-sidebar {
  position: sticky;
  top: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
  padding: 4px 10px 4px 0;
  border-right: 1px solid #e5e7eb;
}

.config-module-nav-item {
  display: flex;
  width: 100%;
  min-height: 56px;
  flex-direction: column;
  gap: 4px;
  align-items: flex-start;
  justify-content: center;
  padding: 9px 10px;
  font: inherit;
  color: #334155;
  text-align: left;
  cursor: pointer;
  background: transparent;
  border: 0;
  border-radius: 6px;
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
  color: #111827;
  background: #eef2f7;
}

.config-module-nav-item.is-active strong {
  font-weight: 700;
}

.config-module-panel {
  min-width: 0;
}

.config-group {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.config-group-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  padding: 0 2px;
}

.config-group-head h3 {
  margin: 0;
  font-size: 16px;
  color: #0f172a;
}

.config-group-head span {
  font-size: 12px;
  color: #64748b;
}

.config-group-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
}

.environment-management {
  padding: 16px;
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
}

.environment-management__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.environment-management__head > div:first-child {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.environment-management__head strong {
  font-size: 14px;
  color: #0f172a;
}

.environment-management__head span {
  font-size: 12px;
  color: #64748b;
}

.environment-management__create {
  display: flex;
  min-width: 280px;
  align-items: center;
  gap: 8px;
}

.environment-management__list {
  display: grid;
  gap: 8px;
}

.environment-management__item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 40px;
  padding: 8px 10px;
  background: #f8fafc;
  border: 1px solid #edf2f7;
  border-radius: 6px;
}

.environment-management__item > div {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 8px;
}

.environment-management__item strong {
  font-size: 13px;
  color: #0f172a;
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
    border-bottom: 1px solid #e5e7eb;
  }

  .config-module-nav-item {
    min-height: 48px;
  }

  .config-group-head,
  .environment-management__head,
  .environment-management__create {
    align-items: stretch;
    flex-direction: column;
  }

  .environment-management__create {
    min-width: 0;
  }
}
</style>
