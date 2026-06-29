<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElButton, ElInput, ElSelect } from 'element-plus'
import type { DockerService } from '@/entities/service'
import type { AgentInfo } from '@/entities/agent'
import { fetchImageRepositories, type ImageRepository } from '@/entities/image-registry'

defineProps<{
  service: DockerService
  agents: AgentInfo[]
  editing: boolean
  saving: boolean
  form: {
    name: string
    defaultAgentId: string
    containerName: string
    imageRepositoryId: string
  }
}>()

const imageRepositories = ref<ImageRepository[]>([])
onMounted(async () => {
  imageRepositories.value = await fetchImageRepositories()
})

const emit = defineEmits<{
  edit: []
  cancel: []
  save: []
}>()
</script>

<template>
  <div class="rounded-lg border border-slate-200 bg-white p-5">
    <div class="mb-4 flex items-center justify-between gap-3">
      <h3 class="section-title">基本信息</h3>
      <ElButton v-if="!editing" size="small" @click="emit('edit')">编辑</ElButton>
      <template v-else>
        <ElButton size="small" @click="emit('cancel')">取消</ElButton>
        <ElButton type="primary" size="small" :loading="saving" @click="emit('save')">保存</ElButton>
      </template>
    </div>
    <div v-if="!editing" class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <div class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">服务名称</span>
        <span class="text-[13px] text-slate-800">{{ service.name }}</span>
      </div>
      <div class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">默认 Agent</span>
        <span class="text-[13px] text-slate-800">{{ agents.find(a => a.device_id === service.default_agent_id)?.remark || service.default_agent_id }}</span>
      </div>
      <div class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">容器名称</span>
        <span class="text-[13px] text-slate-800">{{ service.container_name }}</span>
      </div>
      <div class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">镜像仓库</span>
        <span class="font-mono text-[13px] text-slate-800">{{ service.image_repository }}</span>
      </div>
    </div>
    <div v-else class="grid grid-cols-1 gap-3 md:grid-cols-2">
      <ElInput v-model="form.name" placeholder="服务名称" />
      <ElSelect v-model="form.defaultAgentId" filterable placeholder="默认 Agent">
        <el-option v-for="agent in agents" :key="agent.device_id" :label="agent.remark || agent.device_id" :value="agent.device_id" />
      </ElSelect>
      <ElInput v-model="form.containerName" placeholder="容器名称" />
      <ElSelect v-model="form.imageRepositoryId" filterable placeholder="镜像仓库">
        <el-option
          v-for="repository in imageRepositories"
          :key="repository.id"
          :label="repository.full_name"
          :value="repository.id"
        />
      </ElSelect>
    </div>
  </div>
</template>
