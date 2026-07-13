<script setup lang="ts">
import { ElOption, ElSelect } from 'element-plus'
import type { ProjectNetwork } from '@/entities/project-network'
import type { DockerService } from '@/entities/service'
import SettingsCard from './SettingsCard.vue'
import SettingsField from './SettingsField.vue'
import SettingsFormField from './SettingsFormField.vue'

defineProps<{
  service: DockerService
  networks: ProjectNetwork[]
  editing: boolean
  saving: boolean
  form: {
    networkIds: string[]
  }
}>()

const emit = defineEmits<{
  edit: []
  cancel: []
  save: []
}>()
</script>

<template>
  <SettingsCard
    title="网络"
    description="将服务连接到当前项目环境中的一个或多个 Docker 网络。"
    footer-text="网络变更会在下次部署时应用"
    :editing="editing"
    :saving="saving"
    @edit="emit('edit')"
    @cancel="emit('cancel')"
    @save="emit('save')"
  >
    <div v-if="!editing" class="grid grid-cols-1 gap-4">
      <SettingsField
        label="已连接网络"
        :value="service.networks.length ? service.networks.map(network => `${network.name} / ${network.docker_name}`).join(', ') : '-'"
        mono
      />
    </div>
    <div v-else class="grid grid-cols-1 gap-4">
      <SettingsFormField label="项目网络">
        <ElSelect v-model="form.networkIds" multiple clearable collapse-tags collapse-tags-tooltip placeholder="不使用项目网络">
          <ElOption
            v-for="network in networks"
            :key="network.id"
            :label="`${network.name} / ${network.docker_name}`"
            :value="network.id"
          />
        </ElSelect>
      </SettingsFormField>
    </div>
  </SettingsCard>
</template>
