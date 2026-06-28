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
  <div class="config-section">
    <div class="config-section-header">
      <h3 class="section-title">基本信息</h3>
      <ElButton v-if="!editing" size="small" @click="emit('edit')">编辑</ElButton>
      <template v-else>
        <ElButton size="small" @click="emit('cancel')">取消</ElButton>
        <ElButton type="primary" size="small" :loading="saving" @click="emit('save')">保存</ElButton>
      </template>
    </div>
    <div v-if="!editing" class="config-grid">
      <div class="config-item">
        <span class="config-label">服务名称</span>
        <span class="config-value">{{ service.name }}</span>
      </div>
      <div class="config-item">
        <span class="config-label">默认 Agent</span>
        <span class="config-value">{{ agents.find(a => a.device_id === service.default_agent_id)?.remark || service.default_agent_id }}</span>
      </div>
      <div class="config-item">
        <span class="config-label">容器名称</span>
        <span class="config-value">{{ service.container_name }}</span>
      </div>
      <div class="config-item">
        <span class="config-label">镜像仓库</span>
        <span class="config-value mono">{{ service.image_repository }}</span>
      </div>
    </div>
    <div v-else class="config-form-grid">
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
