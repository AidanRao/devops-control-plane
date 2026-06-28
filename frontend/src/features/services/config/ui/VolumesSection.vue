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
  <div class="config-section">
    <div class="config-section-header">
      <h3 class="section-title">卷挂载</h3>
      <ElButton v-if="!editing" size="small" @click="emit('edit')">编辑</ElButton>
      <template v-else>
        <ElButton size="small" :icon="Plus" @click="emit('addVolume')">添加</ElButton>
        <ElButton size="small" @click="emit('cancel')">取消</ElButton>
        <ElButton type="primary" size="small" :loading="saving" @click="emit('save')">保存</ElButton>
      </template>
    </div>
    <div v-if="!editing">
      <div v-if="service.volumes.length" class="config-list">
        <div v-for="volume in service.volumes" :key="volume" class="config-list-item">
          <span class="mono">{{ volume }}</span>
        </div>
      </div>
      <div v-else class="empty-state">未配置卷挂载</div>
    </div>
    <div v-else>
      <div v-if="form.volumes.length" class="config-entry-table">
        <div class="config-entry-header config-entry-header--volumes">
          <span>来源路径</span>
          <span>容器路径</span>
          <span>选项</span>
          <span />
        </div>
        <div v-for="row in form.volumes" :key="row.id" class="config-entry-row config-entry-row--volumes">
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
