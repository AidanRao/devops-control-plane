<script setup lang="ts">
import { ElButton, ElInput } from 'element-plus'
import { Delete, Plus } from '@element-plus/icons-vue'
import type { DockerService } from '@/entities/service'
import type { EnvRow } from '@/features/services/config/model/serviceConfigForm'

defineProps<{
  service: DockerService
  editing: boolean
  saving: boolean
  form: {
    env: EnvRow[]
  }
}>()

const emit = defineEmits<{
  edit: []
  cancel: []
  save: []
  addEnv: []
  removeEnv: [id: number]
}>()
</script>

<template>
  <div class="rounded-lg border border-slate-200 bg-white p-5">
    <div class="mb-4 flex items-center justify-between gap-3">
      <h3 class="section-title">环境变量</h3>
      <ElButton v-if="!editing" size="small" @click="emit('edit')">编辑</ElButton>
      <template v-else>
        <ElButton size="small" :icon="Plus" @click="emit('addEnv')">添加</ElButton>
        <ElButton size="small" @click="emit('cancel')">取消</ElButton>
        <ElButton type="primary" size="small" :loading="saving" @click="emit('save')">保存</ElButton>
      </template>
    </div>
    <div v-if="!editing">
      <div v-if="Object.keys(service.env).length" class="flex flex-col gap-2">
        <div v-for="(value, key) in service.env" :key="key" class="flex items-center justify-between rounded-md bg-slate-50 px-3 py-2 text-[13px]">
          <span class="font-medium text-slate-800">{{ key }}</span>
          <span class="font-mono text-slate-500">{{ value }}</span>
        </div>
      </div>
      <div v-else class="empty-state">未配置环境变量</div>
    </div>
    <div v-else>
      <div v-if="form.env.length" class="flex flex-col gap-2">
        <div class="grid grid-cols-1 rounded-md bg-slate-100 px-3 py-2 text-xs font-semibold text-slate-500 md:grid-cols-[1fr_1fr_40px]">
          <span>名称</span>
          <span>值</span>
          <span />
        </div>
        <div v-for="row in form.env" :key="row.id" class="grid grid-cols-1 items-center gap-2 md:grid-cols-[1fr_1fr_40px]">
          <ElInput v-model="row.key" placeholder="APP_ENV" />
          <ElInput v-model="row.value" placeholder="prod" />
          <ElButton :icon="Delete" circle size="small" @click="emit('removeEnv', row.id)" />
        </div>
      </div>
      <div v-else class="empty-state">未配置环境变量</div>
    </div>
  </div>
</template>
