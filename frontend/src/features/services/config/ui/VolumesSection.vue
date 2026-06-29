<script setup lang="ts">
import { ElButton, ElInput } from 'element-plus'
import { Delete, Plus } from '@element-plus/icons-vue'
import type { DockerService } from '@/entities/service'
import type { VolumeRow } from '@/features/services/config/model/serviceConfigForm'

defineProps<{
  service: DockerService
  editing: boolean
  saving: boolean
  form: {
    volumes: VolumeRow[]
  }
}>()

const emit = defineEmits<{
  edit: []
  cancel: []
  save: []
  addVolume: []
  removeVolume: [id: number]
}>()
</script>

<template>
  <div class="rounded-lg border border-slate-200 bg-white p-5">
    <div class="mb-4 flex items-center justify-between gap-3">
      <h3 class="section-title">卷挂载</h3>
      <ElButton v-if="!editing" size="small" @click="emit('edit')">编辑</ElButton>
      <template v-else>
        <ElButton size="small" :icon="Plus" @click="emit('addVolume')">添加</ElButton>
        <ElButton size="small" @click="emit('cancel')">取消</ElButton>
        <ElButton type="primary" size="small" :loading="saving" @click="emit('save')">保存</ElButton>
      </template>
    </div>
    <div v-if="!editing">
      <div v-if="service.volumes.length" class="flex flex-col gap-2">
        <div v-for="volume in service.volumes" :key="volume" class="flex items-center justify-between rounded-md bg-slate-50 px-3 py-2 text-[13px]">
          <span class="font-mono text-slate-800">{{ volume }}</span>
        </div>
      </div>
      <div v-else class="empty-state">未配置卷挂载</div>
    </div>
    <div v-else>
      <div v-if="form.volumes.length" class="flex flex-col gap-2">
        <div class="grid grid-cols-1 rounded-md bg-slate-100 px-3 py-2 text-xs font-semibold text-slate-500 md:grid-cols-[minmax(0,1.1fr)_minmax(0,1.1fr)_minmax(72px,0.5fr)_40px]">
          <span>来源路径</span>
          <span>容器路径</span>
          <span>选项</span>
          <span />
        </div>
        <div v-for="row in form.volumes" :key="row.id" class="grid grid-cols-1 items-center gap-2 md:grid-cols-[minmax(0,1.1fr)_minmax(0,1.1fr)_minmax(72px,0.5fr)_40px]">
          <ElInput v-model="row.source" placeholder="/data/app" />
          <ElInput v-model="row.target" placeholder="/app/data" />
          <ElInput v-model="row.mode" placeholder="ro" />
          <ElButton :icon="Delete" circle size="small" @click="emit('removeVolume', row.id)" />
        </div>
      </div>
      <div v-else class="empty-state">未配置卷挂载</div>
    </div>
  </div>
</template>
