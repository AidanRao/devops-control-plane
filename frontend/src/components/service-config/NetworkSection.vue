<script setup lang="ts">
import { ElButton, ElInput, ElOption, ElSelect } from 'element-plus'
import type { DockerService, ProjectNetwork } from '@/api/deployments'

defineProps<{
  service: DockerService
  networks: ProjectNetwork[]
  editing: boolean
  saving: boolean
  form: {
    networkId: string
    restartPolicy: string
  }
}>()

const emit = defineEmits<{
  edit: []
  cancel: []
  save: []
}>()
</script>

<template>
  <div class="config-section">
    <div class="config-section-header">
      <h3 class="section-title">网络与策略</h3>
      <ElButton v-if="!editing" size="small" @click="emit('edit')">编辑</ElButton>
      <template v-else>
        <ElButton size="small" @click="emit('cancel')">取消</ElButton>
        <ElButton type="primary" size="small" :loading="saving" @click="emit('save')">保存</ElButton>
      </template>
    </div>
    <div v-if="!editing" class="config-grid">
      <div class="config-item">
        <span class="config-label">网络</span>
        <span class="config-value">
          {{ service.network_name ? `${service.network_name} / ${service.network_docker_name}` : '-' }}
        </span>
      </div>
      <div class="config-item">
        <span class="config-label">重启策略</span>
        <span class="config-value">{{ service.restart_policy }}</span>
      </div>
    </div>
    <div v-else class="config-form-grid">
      <ElSelect v-model="form.networkId" clearable placeholder="不使用项目网络">
        <ElOption label="不使用项目网络" value="" />
        <ElOption
          v-for="network in networks"
          :key="network.id"
          :label="`${network.name} / ${network.docker_name}`"
          :value="network.id"
        />
      </ElSelect>
      <ElInput v-model="form.restartPolicy" placeholder="重启策略" />
    </div>
  </div>
</template>
