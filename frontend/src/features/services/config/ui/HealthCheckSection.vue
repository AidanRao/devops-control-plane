<script setup lang="ts">
import { ElButton, ElInput } from 'element-plus'
import type { DockerService } from '@/entities/service'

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
  <div class="config-section">
    <div class="config-section-header">
      <h3 class="section-title">健康检查</h3>
      <ElButton v-if="!editing" size="small" @click="emit('edit')">编辑</ElButton>
      <template v-else>
        <ElButton size="small" @click="emit('cancel')">取消</ElButton>
        <ElButton type="primary" size="small" :loading="saving" @click="emit('save')">保存</ElButton>
      </template>
    </div>
    <div v-if="!editing" class="config-grid">
      <div class="config-item">
        <span class="config-label">检查端口</span>
        <span class="config-value">{{ service.health_check_port || '跳过' }}</span>
      </div>
      <div class="config-item">
        <span class="config-label">检查路径</span>
        <span class="config-value">{{ service.health_check_path }}</span>
      </div>
      <div class="config-item">
        <span class="config-label">超时时间</span>
        <span class="config-value">{{ service.health_check_timeout_seconds }} 秒</span>
      </div>
      <div class="config-item">
        <span class="config-label">检查间隔</span>
        <span class="config-value">{{ service.health_check_interval_seconds }} 秒</span>
      </div>
      <div class="config-item">
        <span class="config-label">重试次数</span>
        <span class="config-value">{{ service.health_check_retries }}</span>
      </div>
    </div>
    <div v-else class="config-form-grid">
      <ElInput v-model.number="form.healthCheckPort" type="number" placeholder="容器内健康检查端口，0 为跳过" />
      <ElInput v-model="form.healthCheckPath" placeholder="健康检查路径，例如 /health" />
      <ElInput v-model.number="form.healthCheckTimeoutSeconds" type="number" placeholder="超时秒数" />
      <ElInput v-model.number="form.healthCheckIntervalSeconds" type="number" placeholder="间隔秒数" />
      <ElInput v-model.number="form.healthCheckRetries" type="number" placeholder="重试次数" />
    </div>
  </div>
</template>
