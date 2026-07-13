<script setup lang="ts">
import { ElInput } from 'element-plus'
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
    title="健康检查"
    description="定期检查服务是否可用；检查失败时，发布流程会等待或报告异常。"
    footer-text="设置容器内的 HTTP 健康检查"
    :editing="editing"
    :saving="saving"
    @edit="emit('edit')"
    @cancel="emit('cancel')"
    @save="emit('save')"
  >
    <div v-if="!editing" class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <SettingsField label="检查端口" :value="service.health_check_port || '跳过'" mono />
      <SettingsField label="检查路径" :value="service.health_check_path" mono />
      <SettingsField label="超时时间" :value="`${service.health_check_timeout_seconds} 秒`" />
      <SettingsField label="检查间隔" :value="`${service.health_check_interval_seconds} 秒`" />
      <SettingsField label="重试次数" :value="service.health_check_retries" />
    </div>
    <div v-else class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <SettingsFormField label="检查端口">
        <ElInput v-model.number="form.healthCheckPort" type="number" placeholder="容器内端口" />
      </SettingsFormField>
      <SettingsFormField label="检查路径">
        <ElInput v-model="form.healthCheckPath" placeholder="例如 /health" />
      </SettingsFormField>
      <SettingsFormField label="超时时间（秒）">
        <ElInput v-model.number="form.healthCheckTimeoutSeconds" type="number" placeholder="超时秒数" />
      </SettingsFormField>
      <SettingsFormField label="检查间隔（秒）">
        <ElInput v-model.number="form.healthCheckIntervalSeconds" type="number" placeholder="间隔秒数" />
      </SettingsFormField>
      <SettingsFormField label="重试次数">
        <ElInput v-model.number="form.healthCheckRetries" type="number" placeholder="重试次数" />
      </SettingsFormField>
    </div>
  </SettingsCard>
</template>
