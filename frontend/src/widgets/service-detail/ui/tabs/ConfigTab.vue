<script setup lang="ts">
import type { DockerService } from '@/entities/service'
import type { ProjectNetwork } from '@/entities/project-network'
import type { AgentInfo } from '@/entities/agent'
import BasicInfoSection from '@/features/services/config/ui/BasicInfoSection.vue'
import BuildSection from '@/features/services/config/ui/BuildSection.vue'
import ContainerDataSection from '@/features/services/config/ui/ContainerDataSection.vue'
import NetworkSection from '@/features/services/config/ui/NetworkSection.vue'
import RuntimeSection from '@/features/services/config/ui/RuntimeSection.vue'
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
    <RuntimeSection
      :service="service"
      :editing="editingSection === 'runtime'"
      :saving="saving"
      :form="configForm"
      @edit="emit('startEdit', 'runtime')"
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
    <ContainerDataSection
      :service="service"
      :editing="editingSection === 'data'"
      :saving="saving"
      :form="configForm"
      @edit="emit('startEdit', 'data')"
      @cancel="emit('cancelEdit')"
      @save="emit('save')"
      @add-port="emit('addPort')"
      @remove-port="emit('removePort', $event)"
      @add-env="emit('addEnv')"
      @remove-env="emit('removeEnv', $event)"
      @add-volume="emit('addVolume')"
      @remove-volume="emit('removeVolume', $event)"
    />
  </div>
</template>
