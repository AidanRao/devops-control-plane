<script setup lang="ts">
import { ElButton, ElInput } from 'element-plus'
import { Delete, Plus } from '@element-plus/icons-vue'
import type { DockerService } from '@/entities/service'
import type { PortRow } from '@/features/services/config/model/serviceConfigForm'

defineProps<{
  service: DockerService
  editing: boolean
  saving: boolean
  form: {
    ports: PortRow[]
  }
}>()

const emit = defineEmits<{
  edit: []
  cancel: []
  save: []
  addPort: []
  removePort: [id: number]
}>()
</script>

<template>
  <div class="rounded-lg border border-slate-200 bg-white p-5">
    <div class="mb-4 flex items-center justify-between gap-3">
      <h3 class="section-title">端口映射</h3>
      <ElButton v-if="!editing" size="small" @click="emit('edit')">编辑</ElButton>
      <template v-else>
        <ElButton size="small" :icon="Plus" @click="emit('addPort')">添加</ElButton>
        <ElButton size="small" @click="emit('cancel')">取消</ElButton>
        <ElButton type="primary" size="small" :loading="saving" @click="emit('save')">保存</ElButton>
      </template>
    </div>
    <div v-if="!editing">
      <div v-if="service.ports.length" class="flex flex-col gap-2">
        <div v-for="port in service.ports" :key="port" class="flex items-center justify-between rounded-md bg-slate-50 px-3 py-2 text-[13px]">
          <span class="font-mono text-slate-800">{{ port }}</span>
        </div>
      </div>
      <div v-else class="empty-state">未配置端口映射</div>
    </div>
    <div v-else>
      <div v-if="form.ports.length" class="flex flex-col gap-2">
        <div class="grid grid-cols-1 rounded-md bg-slate-100 px-3 py-2 text-xs font-semibold text-slate-500 md:grid-cols-[1fr_1fr_40px]">
          <span>主机端口</span>
          <span>容器端口</span>
          <span />
        </div>
        <div v-for="row in form.ports" :key="row.id" class="grid grid-cols-1 items-center gap-2 md:grid-cols-[1fr_1fr_40px]">
          <ElInput v-model="row.host" placeholder="8080" />
          <ElInput v-model="row.container" placeholder="80" />
          <ElButton :icon="Delete" circle size="small" @click="emit('removePort', row.id)" />
        </div>
      </div>
      <div v-else class="empty-state">未配置端口映射</div>
    </div>
  </div>
</template>
