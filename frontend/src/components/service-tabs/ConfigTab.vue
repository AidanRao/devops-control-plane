<script setup lang="ts">
import type { DockerService, ProjectNetwork } from '@/api/deployments'
import type { AgentInfo } from '@/api/agents'
import BasicInfoSection from '@/components/service-config/BasicInfoSection.vue'
import NetworkSection from '@/components/service-config/NetworkSection.vue'
import BuildSection from '@/components/service-config/BuildSection.vue'
import PortsSection from '@/components/service-config/PortsSection.vue'
import EnvSection from '@/components/service-config/EnvSection.vue'
import VolumesSection from '@/components/service-config/VolumesSection.vue'
import HealthCheckSection from '@/components/service-config/HealthCheckSection.vue'
import type { ServiceConfigForm } from '@/features/services/config/model/serviceConfigForm'

defineProps<{
  service: DockerService | null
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
  <div v-if="service" class="config-content">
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
    <PortsSection
      :service="service"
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
      :service="service"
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
      :service="service"
      :editing="editingSection === 'volumes'"
      :saving="saving"
      :form="configForm"
      @edit="emit('startEdit', 'volumes')"
      @cancel="emit('cancelEdit')"
      @save="emit('save')"
      @add-volume="emit('addVolume')"
      @remove-volume="emit('removeVolume', $event)"
    />
    <HealthCheckSection
      :service="service"
      :editing="editingSection === 'healthcheck'"
      :saving="saving"
      :form="configForm"
      @edit="emit('startEdit', 'healthcheck')"
      @cancel="emit('cancelEdit')"
      @save="emit('save')"
    />
  </div>
</template>
