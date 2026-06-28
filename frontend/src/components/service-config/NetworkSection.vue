<script setup lang="ts">
import { ElButton, ElOption, ElSelect } from 'element-plus'
import type { ProjectNetwork } from '@/entities/project-network'
import type { DockerService } from '@/entities/service'

defineProps<{
  service: DockerService
  networks: ProjectNetwork[]
  editing: boolean
  saving: boolean
  form: {
    networkIds: string[]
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
      <h3 class="section-title">网络</h3>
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
          {{ service.networks.length ? service.networks.map(network => `${network.name} / ${network.docker_name}`).join(', ') : '-' }}
        </span>
      </div>
    </div>
    <div v-else class="config-form-grid">
      <ElSelect v-model="form.networkIds" multiple clearable collapse-tags collapse-tags-tooltip placeholder="不使用项目网络">
        <ElOption
          v-for="network in networks"
          :key="network.id"
          :label="`${network.name} / ${network.docker_name}`"
          :value="network.id"
        />
      </ElSelect>
    </div>
  </div>
</template>
