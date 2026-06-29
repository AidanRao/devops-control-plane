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
  <div class="rounded-lg border border-slate-200 bg-white p-5">
    <div class="mb-4 flex items-center justify-between gap-3">
      <h3 class="section-title">健康检查</h3>
      <ElButton v-if="!editing" size="small" @click="emit('edit')">编辑</ElButton>
      <template v-else>
        <ElButton size="small" @click="emit('cancel')">取消</ElButton>
        <ElButton type="primary" size="small" :loading="saving" @click="emit('save')">保存</ElButton>
      </template>
    </div>
    <div v-if="!editing" class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <div class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">检查端口</span>
        <span class="text-[13px] text-slate-800">{{ service.health_check_port || '跳过' }}</span>
      </div>
      <div class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">检查路径</span>
        <span class="text-[13px] text-slate-800">{{ service.health_check_path }}</span>
      </div>
      <div class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">超时时间</span>
        <span class="text-[13px] text-slate-800">{{ service.health_check_timeout_seconds }} 秒</span>
      </div>
      <div class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">检查间隔</span>
        <span class="text-[13px] text-slate-800">{{ service.health_check_interval_seconds }} 秒</span>
      </div>
      <div class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">重试次数</span>
        <span class="text-[13px] text-slate-800">{{ service.health_check_retries }}</span>
      </div>
    </div>
    <div v-else class="grid grid-cols-1 gap-3 md:grid-cols-2">
      <ElInput v-model.number="form.healthCheckPort" type="number" placeholder="容器内健康检查端口，0 为跳过" />
      <ElInput v-model="form.healthCheckPath" placeholder="健康检查路径，例如 /health" />
      <ElInput v-model.number="form.healthCheckTimeoutSeconds" type="number" placeholder="超时秒数" />
      <ElInput v-model.number="form.healthCheckIntervalSeconds" type="number" placeholder="间隔秒数" />
      <ElInput v-model.number="form.healthCheckRetries" type="number" placeholder="重试次数" />
    </div>
  </div>
</template>
