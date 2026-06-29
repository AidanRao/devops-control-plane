<script setup lang="ts">
import { ElButton, ElInput, ElInputNumber, ElOption, ElSelect } from 'element-plus'
import type { DockerService } from '@/entities/service'

defineProps<{
  service: DockerService
  editing: boolean
  saving: boolean
  form: {
    memoryLimitMb: number
    cpuLimit: number
    restartPolicy: string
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
      <h3 class="section-title">运行资源与策略</h3>
      <ElButton v-if="!editing" size="small" @click="emit('edit')">编辑</ElButton>
      <template v-else>
        <ElButton size="small" @click="emit('cancel')">取消</ElButton>
        <ElButton type="primary" size="small" :loading="saving" @click="emit('save')">保存</ElButton>
      </template>
    </div>
    <div v-if="!editing" class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <div class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">最大内存</span>
        <span class="text-[13px] text-slate-800">{{ service.memory_limit_mb > 0 ? `${service.memory_limit_mb} MB` : '不限制' }}</span>
      </div>
      <div class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">最大 CPU</span>
        <span class="text-[13px] text-slate-800">{{ service.cpu_limit > 0 ? service.cpu_limit : '不限制' }}</span>
      </div>
      <div class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">重启策略</span>
        <span class="text-[13px] text-slate-800">{{ service.restart_policy }}</span>
      </div>
      <div class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">健康检查</span>
        <span class="text-[13px] text-slate-800">{{ service.health_check_port ? `${service.health_check_path} :${service.health_check_port}` : '跳过' }}</span>
      </div>
      <div class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">检查间隔</span>
        <span class="text-[13px] text-slate-800">{{ service.health_check_interval_seconds }} 秒</span>
      </div>
      <div class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">失败重试</span>
        <span class="text-[13px] text-slate-800">{{ service.health_check_retries }} 次</span>
      </div>
    </div>
    <div v-else class="grid grid-cols-1 gap-3 md:grid-cols-2">
      <ElInputNumber v-model="form.memoryLimitMb" :min="0" controls-position="right" placeholder="最大内存 MB" />
      <ElInputNumber v-model="form.cpuLimit" :min="0" :step="0.1" controls-position="right" placeholder="最大 CPU" />
      <ElSelect v-model="form.restartPolicy" placeholder="重启策略">
        <ElOption label="unless-stopped" value="unless-stopped" />
        <ElOption label="always" value="always" />
        <ElOption label="on-failure" value="on-failure" />
        <ElOption label="no" value="no" />
      </ElSelect>
      <ElInput v-model.number="form.healthCheckPort" type="number" placeholder="健康检查端口，0 为跳过" />
      <ElInput v-model="form.healthCheckPath" placeholder="健康检查路径，例如 /health" />
      <ElInput v-model.number="form.healthCheckTimeoutSeconds" type="number" placeholder="超时秒数" />
      <ElInput v-model.number="form.healthCheckIntervalSeconds" type="number" placeholder="间隔秒数" />
      <ElInput v-model.number="form.healthCheckRetries" type="number" placeholder="重试次数" />
    </div>
  </div>
</template>
