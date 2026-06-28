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
  <div class="config-section">
    <div class="config-section-header">
      <h3 class="section-title">端口映射</h3>
      <ElButton v-if="!editing" size="small" @click="emit('edit')">编辑</ElButton>
      <template v-else>
        <ElButton size="small" :icon="Plus" @click="emit('addPort')">添加</ElButton>
        <ElButton size="small" @click="emit('cancel')">取消</ElButton>
        <ElButton type="primary" size="small" :loading="saving" @click="emit('save')">保存</ElButton>
      </template>
    </div>
    <div v-if="!editing">
      <div v-if="service.ports.length" class="config-list">
        <div v-for="port in service.ports" :key="port" class="config-list-item">
          <span class="mono">{{ port }}</span>
        </div>
      </div>
      <div v-else class="empty-state">未配置端口映射</div>
    </div>
    <div v-else>
      <div v-if="form.ports.length" class="config-entry-table">
        <div class="config-entry-header">
          <span>主机端口</span>
          <span>容器端口</span>
          <span />
        </div>
        <div v-for="row in form.ports" :key="row.id" class="config-entry-row">
          <ElInput v-model="row.host" placeholder="8080" />
          <ElInput v-model="row.container" placeholder="80" />
          <ElButton :icon="Delete" circle size="small" @click="emit('removePort', row.id)" />
        </div>
      </div>
      <div v-else class="empty-state">未配置端口映射</div>
    </div>
  </div>
</template>
