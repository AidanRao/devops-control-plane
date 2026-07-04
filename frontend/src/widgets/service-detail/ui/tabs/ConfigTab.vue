<script setup lang="ts">
import { computed, ref } from 'vue'
import type { DockerService } from '@/entities/service'
import type { ProjectNetwork } from '@/entities/project-network'
import type { ProjectEnvironment } from '@/entities/project'
import type { AgentInfo } from '@/entities/agent'
import { ElButton, ElInput, ElPopconfirm, ElTag } from 'element-plus'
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
}>()

const newEnvironmentName = ref('')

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
  <div v-if="service && environmentService" class="config-content">
    <section class="config-group">
      <div class="config-group-head">
        <h3>通用配置</h3>
        <span>所有环境共享</span>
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
      <HealthCheckSection
        :service="service"
        :editing="editingSection === 'health'"
        :saving="saving"
        :form="configForm"
        @edit="emit('startEdit', 'health')"
        @cancel="emit('cancelEdit')"
        @save="emit('save')"
      />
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
    </section>

    <section class="config-group">
      <div class="config-group-head">
        <h3>环境配置</h3>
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
  </div>
</template>
