<script setup lang="ts">
import { ElOption, ElSwitch } from 'element-plus'
import type { AgentInfo } from '@/entities/agent'
import type { DockerService } from '@/entities/service'
import type { ServiceDefinitionForm } from '../model/serviceConfigForm'
import SettingsCard from './SettingsCard.vue'
import SettingsField from './SettingsField.vue'
import SettingsFormField from './SettingsFormField.vue'
import { UiSelect } from '@/shared/ui'

defineProps<{
  service: DockerService
  agents: AgentInfo[]
  editing: boolean
  saving: boolean
  form: ServiceDefinitionForm
}>()

const emit = defineEmits<{
  edit: []
  cancel: []
  save: []
}>()
</script>

<template>
  <SettingsCard
    title="Build Machine"
    description="选择负责拉取代码并执行镜像构建的 Agent。"
    footer-text="构建配置可以在启用前预先完成"
    :editing="editing"
    :saving="saving"
    @edit="emit('edit')"
    @cancel="emit('cancel')"
    @save="emit('save')"
  >
    <div v-if="!editing" class="build-machine-grid">
      <SettingsField label="构建启用" :value="service.build.enabled ? '是' : '否'" />
      <SettingsField
        label="构建 Agent"
        :value="agents.find(agent => agent.device_id === service.build.agent_id)?.remark || service.build.agent_id"
      />
    </div>
    <div v-else class="build-machine-grid">
      <SettingsFormField label="启用构建">
        <ElSwitch v-model="form.buildEnabled" />
      </SettingsFormField>
      <SettingsFormField label="构建 Agent">
        <UiSelect v-model="form.buildAgentId" filterable clearable placeholder="选择构建 Agent">
          <ElOption
            v-for="agent in agents"
            :key="agent.device_id"
            :label="agent.remark || agent.device_id"
            :value="agent.device_id"
          />
        </UiSelect>
      </SettingsFormField>
    </div>
  </SettingsCard>
</template>

<style scoped>
.build-machine-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

@media (max-width: 640px) {
  .build-machine-grid {
    grid-template-columns: 1fr;
  }
}
</style>
