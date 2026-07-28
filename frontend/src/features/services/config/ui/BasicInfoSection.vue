<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElOption } from 'element-plus'
import type { DockerService } from '@/entities/service'
import type { AgentInfo } from '@/entities/agent'
import { fetchImageRepositories, type ImageRepository } from '@/entities/image-registry'
import SettingsCard from './SettingsCard.vue'
import SettingsField from './SettingsField.vue'
import SettingsFormField from './SettingsFormField.vue'
import { UiInput, UiSelect } from '@/shared/ui'

defineProps<{
  service: DockerService
  editing: boolean
  saving: boolean
  form: {
    name: string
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
    description="用于识别服务并指定镜像仓库。运行目标由各环境独立配置。"
    footer-text="服务级通用身份"
    :editing="editing"
    :saving="saving"
    @edit="emit('edit')"
    @cancel="emit('cancel')"
    @save="emit('save')"
  >
    <div v-if="!editing" class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <SettingsField label="服务名称" :value="service.name" />
      <SettingsField label="镜像仓库" :value="service.image_repository" mono wide />
    </div>
    <div v-else class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <SettingsFormField label="服务名称">
        <UiInput v-model="form.name" placeholder="服务名称" />
      </SettingsFormField>
      <SettingsFormField label="镜像仓库" wide>
        <UiSelect v-model="form.imageRepositoryId" filterable placeholder="选择镜像仓库">
          <ElOption
            v-for="repository in imageRepositories"
            :key="repository.id"
            :label="repository.full_name"
            :value="repository.id"
          />
        </UiSelect>
      </SettingsFormField>
    </div>
  </SettingsCard>
</template>
