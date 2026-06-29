<script setup lang="ts">
import type { DockerService } from '@/entities/service'
import type { ProjectNetwork } from '@/entities/project-network'
import type { AgentInfo } from '@/entities/agent'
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

defineProps<{
  service: DockerService | null
  environmentService: DockerService | null
  environmentName: string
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
}>()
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
    </section>

    <section class="config-group">
      <div class="config-group-head">
        <h3>环境配置</h3>
        <span>{{ environmentName }}</span>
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
