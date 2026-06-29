<script setup lang="ts">
import { ElButton, ElInput, ElOption, ElSelect } from 'element-plus'
import type { AgentInfo } from '@/entities/agent'
import type { DockerService } from '@/entities/service'

defineProps<{
  service: DockerService
  agents: AgentInfo[]
  editing: boolean
  saving: boolean
  form: {
    defaultAgentId: string
    containerName: string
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
      <h3 class="section-title">运行目标</h3>
      <ElButton v-if="!editing" size="small" @click="emit('edit')">编辑</ElButton>
      <template v-else>
        <ElButton size="small" @click="emit('cancel')">取消</ElButton>
        <ElButton type="primary" size="small" :loading="saving" @click="emit('save')">保存</ElButton>
      </template>
    </div>
    <div v-if="!editing" class="grid grid-cols-1 gap-4 sm:grid-cols-2">
      <div class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">运行 Agent</span>
        <span class="text-[13px] text-slate-800">{{ agents.find(a => a.device_id === service.default_agent_id)?.remark || service.default_agent_id }}</span>
      </div>
      <div class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">容器基础名</span>
        <span class="text-[13px] text-slate-800">{{ service.container_name }}</span>
      </div>
    </div>
    <div v-else class="grid grid-cols-1 gap-3 md:grid-cols-2">
      <ElSelect v-model="form.defaultAgentId" filterable placeholder="运行 Agent">
        <ElOption v-for="agent in agents" :key="agent.device_id" :label="agent.remark || agent.device_id" :value="agent.device_id" />
      </ElSelect>
      <ElInput v-model="form.containerName" placeholder="容器基础名，例如 backend" />
    </div>
  </div>
</template>
