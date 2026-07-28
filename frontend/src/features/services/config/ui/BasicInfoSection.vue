<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElOption } from 'element-plus'
import type { DockerService, ServiceEnvironment } from '@/entities/service'
import { fetchImageRepositories, type ImageRepository } from '@/entities/image-registry'
import SettingsCard from './SettingsCard.vue'
import SettingsField from './SettingsField.vue'
import SettingsFormField from './SettingsFormField.vue'
import { UiInput, UiSelect } from '@/shared/ui'

defineProps<{
  service: DockerService
  environmentService: ServiceEnvironment | null
  editing: boolean
  saving: boolean
  form: {
    name: string
    imageRepositoryId: string
    containerBaseName: string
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
    description="用于识别服务、指定镜像仓库并设置当前环境容器基础名。"
    footer-text="服务基础信息"
    :editing="editing"
    :saving="saving"
    @edit="emit('edit')"
    @cancel="emit('cancel')"
    @save="emit('save')"
  >
    <div v-if="!editing" class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <SettingsField label="服务名称" :value="service.name" />
      <SettingsField label="镜像仓库" :value="service.image_repository" mono wide />
      <SettingsField label="基础容器名" :value="environmentService?.container_base_name" mono />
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
      <SettingsFormField label="基础容器名">
        <UiInput v-model="form.containerBaseName" maxlength="200" placeholder="例如 billing-api" />
      </SettingsFormField>
    </div>
  </SettingsCard>
</template>
