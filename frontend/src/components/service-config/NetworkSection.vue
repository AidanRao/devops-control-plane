<script setup lang="ts">
import { ElButton, ElInput } from 'element-plus'
import type { DockerService } from '@/api/deployments'

defineProps<{
  service: DockerService
  editing: boolean
  saving: boolean
  form: {
    network: string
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
        <span class="config-value">{{ service.network || '-' }}</span>
      </div>
      <div class="config-item">
        <span class="config-label">重启策略</span>
        <span class="config-value">{{ service.restart_policy }}</span>
      </div>
    </div>
    <div v-else class="config-form-grid">
      <ElInput v-model="form.network" placeholder="Docker network" />
      <ElInput v-model="form.restartPolicy" placeholder="重启策略" />
    </div>
  </div>
</template>
