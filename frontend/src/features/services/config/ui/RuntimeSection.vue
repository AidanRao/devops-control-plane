<script setup lang="ts">
import { ElInput, ElInputNumber } from 'element-plus'
import type { DockerService } from '@/entities/service'
import SettingsCard from './SettingsCard.vue'
import SettingsField from './SettingsField.vue'
import SettingsFormField from './SettingsFormField.vue'

defineProps<{
  service: DockerService
  editing: boolean
  saving: boolean
  form: {
    healthCheckPort: number
    healthCheckPath: string
    healthCheckTimeoutSeconds: number
    healthCheckIntervalSeconds: number
    healthCheckRetries: number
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
    title="运行资源与策略"
    description="配置容器的健康检查规则。"
    footer-text="健康检查作用于当前环境"
    :editing="editing"
    :saving="saving"
    @edit="emit('edit')"
    @cancel="emit('cancel')"
    @save="emit('save')"
  >
    <div v-if="!editing" class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <SettingsField label="健康检查端口" :value="service.health_check_port > 0 ? service.health_check_port : '未配置'" />
      <SettingsField label="健康检查路径" :value="service.health_check_path || '未配置'" />
      <SettingsField label="超时时间" :value="service.health_check_timeout_seconds > 0 ? `${service.health_check_timeout_seconds} 秒` : '未配置'" />
      <SettingsField label="检查间隔" :value="service.health_check_interval_seconds > 0 ? `${service.health_check_interval_seconds} 秒` : '未配置'" />
      <SettingsField label="重试次数" :value="service.health_check_retries > 0 ? service.health_check_retries : '未配置'" />
    </div>
    <div v-else class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <SettingsFormField label="健康检查端口">
        <ElInputNumber v-model="form.healthCheckPort" :min="0" controls-position="right" placeholder="健康检查端口" />
      </SettingsFormField>
      <SettingsFormField label="健康检查路径">
        <ElInput v-model="form.healthCheckPath" placeholder="/" />
      </SettingsFormField>
      <SettingsFormField label="超时时间（秒）">
        <ElInputNumber v-model="form.healthCheckTimeoutSeconds" :min="1" controls-position="right" placeholder="超时时间" />
      </SettingsFormField>
      <SettingsFormField label="检查间隔（秒）">
        <ElInputNumber v-model="form.healthCheckIntervalSeconds" :min="1" controls-position="right" placeholder="检查间隔" />
      </SettingsFormField>
      <SettingsFormField label="重试次数">
        <ElInputNumber v-model="form.healthCheckRetries" :min="1" controls-position="right" placeholder="重试次数" />
      </SettingsFormField>
    </div>
  </SettingsCard>
</template>
