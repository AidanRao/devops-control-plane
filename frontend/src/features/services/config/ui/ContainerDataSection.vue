<script setup lang="ts">
import { ElButton, ElInput } from 'element-plus'
import { Delete, Plus } from '@element-plus/icons-vue'
import type { DockerService } from '@/entities/service'
import type { EnvRow, PortRow, VolumeRow } from '@/features/services/config/model/serviceConfigForm'

defineProps<{
  service: DockerService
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
  <div class="config-section">
    <div class="config-section-header">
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
    <div v-if="!editing" class="config-grid">
      <div class="config-item">
        <span class="config-label">端口映射</span>
        <span class="config-value">{{ service.ports.length ? service.ports.join(', ') : '-' }}</span>
      </div>
      <div class="config-item">
        <span class="config-label">环境变量</span>
        <span class="config-value">{{ Object.keys(service.env).length }} 项</span>
      </div>
      <div class="config-item">
        <span class="config-label">卷挂载</span>
        <span class="config-value">{{ service.volumes.length }} 项</span>
      </div>
    </div>
    <div v-else class="config-data-editor">
      <section>
        <div class="config-subtitle">端口映射</div>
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
      </section>

      <section>
        <div class="config-subtitle">环境变量</div>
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
      </section>

      <section>
        <div class="config-subtitle">卷挂载</div>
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
      </section>
    </div>
  </div>
</template>
