<script setup lang="ts">
import { computed } from 'vue'
import { ElButton, ElInput } from 'element-plus'
import { Delete, Plus } from '@element-plus/icons-vue'
import type { DockerService } from '@/entities/service'
import type { PortRow } from '@/features/services/config/model/serviceConfigForm'
import SettingsCard from './SettingsCard.vue'

const props = defineProps<{
  service: DockerService
  editing: boolean
  saving: boolean
  form: { ports: PortRow[] }
}>()

const readonlyPorts = computed(() => props.service.ports.map((value) => {
  const parts = value.split(':')
  return {
    value,
    host: parts.length > 1 ? parts.slice(0, -1).join(':') : '',
    container: parts.length > 1 ? parts[parts.length - 1] : parts[0] ?? '',
  }
}))

const emit = defineEmits<{
  edit: []
  cancel: []
  save: []
  addPort: []
  removePort: [id: number]
}>()
</script>

<template>
  <SettingsCard
    title="端口映射"
    description="将宿主机端口映射到容器端口，让服务可以从容器外部访问。"
    footer-text="端口映射在服务重新部署后生效"
    :editing="editing"
    :saving="saving"
    @edit="emit('edit')"
    @cancel="emit('cancel')"
    @save="emit('save')"
  >
    <div v-if="!editing">
      <div v-if="readonlyPorts.length" class="settings-table">
        <div class="settings-table__head settings-table__port-grid">
          <span>主机端口</span>
          <span>容器端口</span>
          <span />
        </div>
        <div v-for="row in readonlyPorts" :key="row.value" class="settings-table__row settings-table__port-grid">
          <span class="settings-table__cell">{{ row.host || '-' }}</span>
          <span class="settings-table__cell">{{ row.container || '-' }}</span>
          <span />
        </div>
      </div>
      <div v-else class="empty-state">未配置端口映射</div>
    </div>
    <div v-else>
      <div v-if="form.ports.length" class="settings-table">
        <div class="settings-table__head settings-table__port-grid">
          <span>主机端口</span>
          <span>容器端口</span>
          <span />
        </div>
        <div v-for="row in form.ports" :key="row.id" class="settings-table__row settings-table__port-grid">
          <ElInput v-model="row.host" placeholder="8080" />
          <ElInput v-model="row.container" placeholder="80" />
          <ElButton :icon="Delete" circle size="small" aria-label="删除端口映射" @click="emit('removePort', row.id)" />
        </div>
      </div>
      <div v-else class="empty-state">未配置端口映射，请先添加一项</div>
    </div>
    <template v-if="editing" #actions>
      <ElButton size="small" :icon="Plus" @click="emit('addPort')">添加</ElButton>
    </template>
  </SettingsCard>
</template>

<style scoped>
.settings-table { display: flex; flex-direction: column; gap: 8px; }
.settings-table__head,
.settings-table__row { display: grid; align-items: center; gap: 10px; }
.settings-table__head { padding: 0 2px; font-size: 12px; font-weight: 500; color: #71717a; }
.settings-table__port-grid { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) 34px; }
.settings-table__cell { overflow: hidden; min-height: 32px; box-sizing: border-box; padding: 7px 11px; font-family: "Geist Mono", ui-monospace, monospace; font-size: 12px; color: #27272a; text-overflow: ellipsis; white-space: nowrap; border: 1px solid #e4e4e7; border-radius: 8px; }
@media (max-width: 640px) { .settings-table__port-grid { grid-template-columns: 1fr; } .settings-table__head { display: none; } }
</style>
