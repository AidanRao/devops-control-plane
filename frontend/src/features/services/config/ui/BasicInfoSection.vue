<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElInput, ElSelect } from 'element-plus'
import type { DockerService } from '@/entities/service'
import type { AgentInfo } from '@/entities/agent'
import { fetchImageRepositories, type ImageRepository } from '@/entities/image-registry'
import SettingsCard from './SettingsCard.vue'
import SettingsField from './SettingsField.vue'
import SettingsFormField from './SettingsFormField.vue'

defineProps<{
  service: DockerService
  agents: AgentInfo[]
  editing: boolean
  saving: boolean
  form: {
    name: string
    defaultAgentId: string
    containerName: string
    imageRepositoryId: string
  }
}>()

const imageRepositories = ref<ImageRepository[]>([])
onMounted(async () => {
  imageRepositories.value = await fetchImageRepositories()
})

const emit = defineEmits<{
  edit: []
  cancel: []
  save: []
}>()
</script>

<template>
  <SettingsCard
    title="基本信息"
    description="用于识别服务，并指定默认的运行 Agent、容器名称和镜像仓库。"
    footer-text="服务的通用身份与默认运行目标"
    :editing="editing"
    :saving="saving"
    @edit="emit('edit')"
    @cancel="emit('cancel')"
    @save="emit('save')"
  >
    <div v-if="!editing" class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <SettingsField label="服务名称" :value="service.name" />
      <SettingsField label="默认 Agent" :value="agents.find(a => a.device_id === service.default_agent_id)?.remark || service.default_agent_id" />
      <SettingsField label="容器名称" :value="service.container_name" mono />
      <SettingsField label="镜像仓库" :value="service.image_repository" mono wide />
    </div>
    <div v-else class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <SettingsFormField label="服务名称">
        <ElInput v-model="form.name" placeholder="服务名称" />
      </SettingsFormField>
      <SettingsFormField label="默认 Agent">
        <ElSelect v-model="form.defaultAgentId" filterable placeholder="选择默认 Agent">
          <el-option v-for="agent in agents" :key="agent.device_id" :label="agent.remark || agent.device_id" :value="agent.device_id" />
        </ElSelect>
      </SettingsFormField>
      <SettingsFormField label="容器名称">
        <ElInput v-model="form.containerName" placeholder="容器名称" />
      </SettingsFormField>
      <SettingsFormField label="镜像仓库" wide>
        <ElSelect v-model="form.imageRepositoryId" filterable placeholder="选择镜像仓库">
          <el-option
            v-for="repository in imageRepositories"
            :key="repository.id"
            :label="repository.full_name"
            :value="repository.id"
          />
        </ElSelect>
      </SettingsFormField>
    </div>
  </SettingsCard>
</template>
