<script setup lang="ts">
import { ElButton, ElInput } from 'element-plus'
import { Delete, Plus } from '@element-plus/icons-vue'
import type { ServiceEnvironment } from '@/entities/service'
import type { EnvRow, PortRow, VolumeRow } from '@/features/services/config/model/serviceConfigForm'

defineProps<{
  service: ServiceEnvironment
  editing: boolean
  saving: boolean
  form: {
    ports: PortRow[]
    env: EnvRow[]
    volumes: VolumeRow[]
  }
}>()

const emit = defineEmits<{
  edit: []
  cancel: []
  save: []
  addPort: []
  removePort: [id: number]
  addEnv: []
  removeEnv: [id: number]
  addVolume: []
  removeVolume: [id: number]
}>()
</script>

<template>
  <div class="rounded-lg border border-slate-200 bg-white p-5">
    <div class="mb-4 flex items-center justify-between gap-3">
      <h3 class="section-title">端口与数据</h3>
      <ElButton v-if="!editing" size="small" @click="emit('edit')">编辑</ElButton>
      <template v-else>
        <ElButton size="small" :icon="Plus" @click="emit('addPort')">端口</ElButton>
        <ElButton size="small" :icon="Plus" @click="emit('addEnv')">变量</ElButton>
        <ElButton size="small" :icon="Plus" @click="emit('addVolume')">挂载</ElButton>
        <ElButton size="small" @click="emit('cancel')">取消</ElButton>
        <ElButton type="primary" size="small" :loading="saving" @click="emit('save')">保存</ElButton>
      </template>
    </div>
    <div v-if="!editing" class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <div class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">端口映射</span>
        <span class="text-[13px] text-slate-800">{{ service.ports.length ? service.ports.map(port => `${port.host_port}:${port.container_port}`).join(', ') : '-' }}</span>
      </div>
      <div class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">环境变量</span>
        <span class="text-[13px] text-slate-800">{{ service.env.length }} 项</span>
      </div>
      <div class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">卷挂载</span>
        <span class="text-[13px] text-slate-800">{{ service.volumes.length }} 项</span>
      </div>
    </div>
    <div v-else class="flex flex-col gap-[18px]">
      <section>
        <div class="mb-2 text-[13px] font-semibold text-slate-700">端口映射</div>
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
      </section>

      <section>
        <div class="mb-2 text-[13px] font-semibold text-slate-700">环境变量</div>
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
      </section>

      <section>
        <div class="mb-2 text-[13px] font-semibold text-slate-700">卷挂载</div>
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
      </section>
    </div>
  </div>
</template>
