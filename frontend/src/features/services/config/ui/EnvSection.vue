<script setup lang="ts">
import { ElButton, ElInput } from 'element-plus'
import { Delete, Plus } from '@element-plus/icons-vue'
import type { DockerService } from '@/entities/service'
import type { EnvRow } from '@/features/services/config/model/serviceConfigForm'

defineProps<{
  service: DockerService
  editing: boolean
  saving: boolean
  form: {
    env: EnvRow[]
  }
}>()

const emit = defineEmits<{
  edit: []
  cancel: []
  save: []
  addEnv: []
  removeEnv: [id: number]
}>()
</script>

<template>
  <div class="config-section">
    <div class="config-section-header">
      <h3 class="section-title">环境变量</h3>
      <ElButton v-if="!editing" size="small" @click="emit('edit')">编辑</ElButton>
      <template v-else>
        <ElButton size="small" :icon="Plus" @click="emit('addEnv')">添加</ElButton>
        <ElButton size="small" @click="emit('cancel')">取消</ElButton>
        <ElButton type="primary" size="small" :loading="saving" @click="emit('save')">保存</ElButton>
      </template>
    </div>
    <div v-if="!editing">
      <div v-if="Object.keys(service.env).length" class="config-list">
        <div v-for="(value, key) in service.env" :key="key" class="config-list-item">
          <span class="config-list-key">{{ key }}</span>
          <span class="config-list-value">{{ value }}</span>
        </div>
      </div>
      <div v-else class="empty-state">未配置环境变量</div>
    </div>
    <div v-else>
      <div v-if="form.env.length" class="config-entry-table">
        <div class="config-entry-header">
          <span>名称</span>
          <span>值</span>
          <span />
        </div>
        <div v-for="row in form.env" :key="row.id" class="config-entry-row">
          <ElInput v-model="row.key" placeholder="APP_ENV" />
          <ElInput v-model="row.value" placeholder="prod" />
          <ElButton :icon="Delete" circle size="small" @click="emit('removeEnv', row.id)" />
        </div>
      </div>
      <div v-else class="empty-state">未配置环境变量</div>
    </div>
  </div>
</template>
