<script setup lang="ts">
import { ElButton, ElInputNumber, ElOption, ElSelect } from 'element-plus'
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
    </div>
    <div v-else class="grid grid-cols-1 gap-3 md:grid-cols-2">
      <ElInputNumber v-model="form.memoryLimitMb" :min="1" controls-position="right" placeholder="最大内存 MB" />
      <ElInputNumber v-model="form.cpuLimit" :min="0.1" :step="0.1" controls-position="right" placeholder="最大 CPU" />
      <ElSelect v-model="form.restartPolicy" placeholder="重启策略">
        <ElOption label="unless-stopped" value="unless-stopped" />
        <ElOption label="always" value="always" />
        <ElOption label="on-failure" value="on-failure" />
        <ElOption label="no" value="no" />
      </ElSelect>
    </div>
  </div>
</template>
