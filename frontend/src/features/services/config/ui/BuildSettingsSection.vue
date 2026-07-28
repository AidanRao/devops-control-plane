<script setup lang="ts">
import { ref } from 'vue'
import {
  ElCheckbox,
  ElCheckboxGroup,
  ElCollapse,
  ElCollapseItem,
  ElInputNumber,
  ElSwitch,
} from 'element-plus'
import type { DockerService } from '@/entities/service'
import type { ServiceDefinitionForm } from '../model/serviceConfigForm'
import SettingsCard from './SettingsCard.vue'
import SettingsField from './SettingsField.vue'
import SettingsFormField from './SettingsFormField.vue'
import { UiInput } from '@/shared/ui'

defineProps<{
  service: DockerService
  editing: boolean
  saving: boolean
  form: ServiceDefinitionForm
}>()

const emit = defineEmits<{
  edit: []
  cancel: []
  save: []
}>()

const expandedSections = ref<string[]>([])
</script>

<template>
  <SettingsCard
    title="Build Settings"
    description="配置 Docker 构建使用的仓库目录、Dockerfile 与高级执行参数。"
    footer-text="所有路径均相对于 Git 仓库根目录"
    :editing="editing"
    :saving="saving"
    @edit="emit('edit')"
    @cancel="emit('cancel')"
    @save="emit('save')"
  >
    <div v-if="!editing" class="build-settings-grid">
      <SettingsField label="Root Directory" :value="service.build.context_dir || '.'" mono />
      <SettingsField label="Dockerfile Path" :value="service.build.dockerfile_path || 'Dockerfile'" mono />
    </div>
    <div v-else class="build-settings-grid">
      <SettingsFormField
        label="Root Directory"
        hint="Docker build context，相对于 Git 仓库根目录，例如 . 或 services/api。"
      >
        <UiInput v-model="form.buildContextDir" placeholder="." />
      </SettingsFormField>
      <SettingsFormField
        label="Dockerfile Path"
        hint="Dockerfile 相对于 Git 仓库根目录的路径。"
      >
        <UiInput v-model="form.dockerfilePath" placeholder="Dockerfile" />
      </SettingsFormField>
    </div>

    <ElCollapse v-model="expandedSections" class="build-settings-advanced">
      <ElCollapseItem name="advanced">
        <template #title>
          <div class="build-settings-advanced__title">
            <strong>Advanced Build Settings</strong>
          </div>
        </template>

        <div v-if="!editing" class="build-settings-grid build-settings-grid--advanced">
          <SettingsField label="多平台构建" :value="service.build.multi_platform_enabled ? '是' : '否'" />
          <SettingsField label="最长构建时间" :value="`${service.build.timeout_minutes} 分钟`" />
          <SettingsField
            v-if="service.build.multi_platform_enabled"
            label="构建平台"
            :value="service.build.platforms.join(', ')"
            mono
            wide
          />
        </div>
        <div v-else class="build-settings-grid build-settings-grid--advanced">
          <SettingsFormField label="多平台构建">
            <ElSwitch v-model="form.multiPlatformBuildEnabled" />
          </SettingsFormField>
          <SettingsFormField label="最长构建时间（分钟）">
            <ElInputNumber v-model="form.buildTimeoutMinutes" :min="1" :max="60" :step="1" />
          </SettingsFormField>
          <SettingsFormField v-if="form.multiPlatformBuildEnabled" label="构建平台" wide>
            <ElCheckboxGroup v-model="form.buildPlatforms">
              <ElCheckbox value="linux/amd64">linux/amd64</ElCheckbox>
              <ElCheckbox value="linux/arm64">linux/arm64</ElCheckbox>
            </ElCheckboxGroup>
          </SettingsFormField>
        </div>
      </ElCollapseItem>
    </ElCollapse>
  </SettingsCard>
</template>

<style scoped>
.build-settings-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.build-settings-advanced {
  margin-top: 22px;
  border-top: 1px solid #e4e4e7;
  border-bottom: 0;
}

.build-settings-advanced :deep(.el-collapse-item__header) {
  min-height: 54px;
  height: auto;
  line-height: 1.4;
}

.build-settings-advanced :deep(.el-collapse-item__wrap) {
  border-bottom: 0;
}

.build-settings-advanced :deep(.el-collapse-item__content) {
  padding: 4px 0 2px;
}

.build-settings-advanced__title {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 3px;
  padding: 9px 0;
}

.build-settings-advanced__title strong {
  color: #27272a;
  font-size: 13px;
  font-weight: 600;
}

.build-settings-advanced__title span {
  color: #71717a;
  font-size: 11px;
}

.build-settings-grid--advanced {
  padding-bottom: 16px;
}

@media (max-width: 640px) {
  .build-settings-grid {
    grid-template-columns: 1fr;
  }
}
</style>
