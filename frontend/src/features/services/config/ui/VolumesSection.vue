<script setup lang="ts">
import { computed } from 'vue'
import { ElButton } from 'element-plus'
import { Delete, Plus } from '@element-plus/icons-vue'
import type { ServiceEnvironment } from '@/entities/service'
import type { VolumeRow } from '@/features/services/config/model/serviceConfigForm'
import SettingsCard from './SettingsCard.vue'
import { UiInput } from '@/shared/ui'

const props = defineProps<{
  service: ServiceEnvironment
  editing: boolean
  saving: boolean
  form: { volumes: VolumeRow[] }
}>()

const readonlyVolumes = computed(() => props.service.volumes.map((value) => {
  const [source = '', target = '', ...modeParts] = value.split(':')
  return { value, source, target, mode: modeParts.join(':') }
}))

const emit = defineEmits<{
  edit: []
  cancel: []
  save: []
  addVolume: []
  removeVolume: [id: number]
}>()
</script>

<template>
  <SettingsCard
    title="卷挂载"
    description="将宿主机目录或数据卷挂载到容器中，用于持久化或共享文件。"
    footer-text="修改挂载后需要重新部署服务"
    :editing="editing"
    :saving="saving"
    @edit="emit('edit')"
    @cancel="emit('cancel')"
    @save="emit('save')"
  >
    <div v-if="!editing">
      <div v-if="readonlyVolumes.length" class="settings-table">
        <div class="settings-table__head settings-table__volume-grid">
          <span>来源路径</span>
          <span>容器路径</span>
          <span>选项</span>
          <span />
        </div>
        <div v-for="row in readonlyVolumes" :key="row.value" class="settings-table__row settings-table__volume-grid">
          <span class="settings-table__cell">{{ row.source || '-' }}</span>
          <span class="settings-table__cell">{{ row.target || '-' }}</span>
          <span class="settings-table__cell">{{ row.mode || '-' }}</span>
          <span />
        </div>
      </div>
      <div v-else class="empty-state">未配置卷挂载</div>
    </div>
    <div v-else>
      <div v-if="form.volumes.length" class="settings-table">
        <div class="settings-table__head settings-table__volume-grid">
          <span>来源路径</span>
          <span>容器路径</span>
          <span>选项</span>
          <span />
        </div>
        <div v-for="row in form.volumes" :key="row.id" class="settings-table__row settings-table__volume-grid">
          <UiInput v-model="row.source" placeholder="/data/app" />
          <UiInput v-model="row.target" placeholder="/app/data" />
          <UiInput v-model="row.mode" placeholder="ro" />
          <ElButton :icon="Delete" circle size="small" aria-label="删除卷挂载" @click="emit('removeVolume', row.id)" />
        </div>
      </div>
      <div v-else class="empty-state">未配置卷挂载，请先添加一项</div>
    </div>
    <template v-if="editing" #actions>
      <ElButton size="small" :icon="Plus" @click="emit('addVolume')">添加</ElButton>
    </template>
  </SettingsCard>
</template>

<style scoped>
.settings-table { display: flex; flex-direction: column; gap: 8px; }
.settings-table__head,
.settings-table__row { display: grid; align-items: center; gap: 10px; }
.settings-table__head { padding: 0 2px; font-size: 12px; font-weight: 500; color: #71717a; }
.settings-table__volume-grid { grid-template-columns: minmax(0, 1.1fr) minmax(0, 1.1fr) minmax(72px, .45fr) 34px; }
.settings-table__cell { overflow: hidden; min-height: 32px; box-sizing: border-box; padding: 7px 11px; font-family: "Geist Mono", ui-monospace, monospace; font-size: 12px; color: #27272a; text-overflow: ellipsis; white-space: nowrap; border: 1px solid #e4e4e7; border-radius: 8px; }
@media (max-width: 720px) { .settings-table__volume-grid { grid-template-columns: 1fr; } .settings-table__head { display: none; } }
</style>
