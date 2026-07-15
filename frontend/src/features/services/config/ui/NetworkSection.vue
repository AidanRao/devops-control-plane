<script setup lang="ts">
import { ElCheckbox, ElCheckboxGroup } from 'element-plus'
import { Box, Network, Unplug } from 'lucide-vue-next'
import type { ProjectNetwork } from '@/entities/project-network'
import type { DockerService } from '@/entities/service'
import SettingsCard from './SettingsCard.vue'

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
  <SettingsCard
    title="服务网络"
    description="选择服务需要加入的项目逻辑网络。系统会在部署时自动使用当前环境对应的 Docker 网络。"
    footer-text="保存后自动应用到服务的所有环境，并在下次部署时生效"
    :editing="editing"
    :saving="saving"
    @edit="emit('edit')"
    @cancel="emit('cancel')"
    @save="emit('save')"
  >
    <template #header-actions>
      <span class="network-scope-badge">
        <span />
        所有环境
      </span>
    </template>

    <div v-if="!editing && service.networks.length" class="network-connection-list">
      <div v-for="network in service.networks" :key="network.id" class="network-connection-row">
        <span class="network-connection-icon"><Network :size="18" /></span>
        <div class="network-connection-copy">
          <div>
            <strong>{{ network.name }}</strong>
            <span>逻辑网络 · 所有环境自动生效</span>
          </div>
        </div>
        <span class="network-driver"><span /> {{ network.driver }}</span>
      </div>
    </div>

    <div v-else-if="!editing" class="network-empty-state">
      <span><Unplug :size="20" /></span>
      <div>
        <strong>当前服务尚未连接项目网络</strong>
        <p>连接后，同一网络内的服务可直接使用容器名互相访问。</p>
      </div>
    </div>

    <div v-else class="network-editor">
      <div class="network-name-explainer">
        <Box :size="17" />
        <span>无需逐个环境配置。比如选择 backend 后，production 和 dev 会自动加入各自的 backend 网络实例。</span>
      </div>
      <ElCheckboxGroup v-if="networks.length" v-model="form.networkIds" class="network-option-grid">
        <ElCheckbox
          v-for="network in networks"
          :key="network.id"
          :label="network.id"
          class="network-option"
        >
          <span class="network-option-copy">
            <strong>{{ network.name }}</strong>
            <code>自动应用到所有环境</code>
          </span>
        </ElCheckbox>
      </ElCheckboxGroup>
      <div v-else class="network-empty-state is-compact">
        <span><Unplug :size="18" /></span>
        <div>
          <strong>项目中还没有可用网络</strong>
          <p>请先在项目页创建一个逻辑网络。</p>
        </div>
      </div>
    </div>
  </SettingsCard>
</template>

<style scoped>
.network-scope-badge,
.network-driver {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  white-space: nowrap;
  border-radius: 999px;
}

.network-scope-badge {
  padding: 6px 10px;
  color: #166534;
  font-size: 11px;
  font-weight: 600;
  background: #f0fdf4;
  border: 1px solid #dcfce7;
}

.network-scope-badge > span,
.network-driver > span {
  width: 6px;
  height: 6px;
  background: #22c55e;
  border-radius: 50%;
}

.network-connection-list {
  overflow: hidden;
  border: 1px solid #e4e4e7;
  border-radius: 10px;
}

.network-connection-row {
  display: grid;
  grid-template-columns: 38px minmax(0, 1fr) auto;
  align-items: center;
  gap: 12px;
  min-height: 66px;
  padding: 10px 14px;
}

.network-connection-row + .network-connection-row {
  border-top: 1px solid #eeeeef;
}

.network-connection-icon {
  display: grid;
  width: 36px;
  height: 36px;
  color: #2563eb;
  background: #eff6ff;
  border: 1px solid #dbeafe;
  border-radius: 9px;
  place-items: center;
}

.network-connection-copy {
  display: flex;
  min-width: 0;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
}

.network-connection-copy > div {
  display: flex;
  min-width: 110px;
  flex-direction: column;
  gap: 2px;
}

.network-connection-copy strong {
  color: #27272a;
  font-size: 13px;
}

.network-connection-copy span {
  color: #a1a1aa;
  font-size: 10px;
}

.network-connection-copy code,
.network-option-copy code {
  overflow: hidden;
  color: #52525b;
  font-family: "Geist Mono", ui-monospace, monospace;
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.network-driver {
  padding: 4px 8px;
  color: #52525b;
  font-family: "Geist Mono", ui-monospace, monospace;
  font-size: 10px;
  background: #fafafa;
  border: 1px solid #e4e4e7;
}

.network-empty-state {
  display: flex;
  min-height: 104px;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 18px;
  color: #71717a;
  background: #fafafa;
  border: 1px dashed #d4d4d8;
  border-radius: 10px;
}

.network-empty-state > span {
  display: grid;
  flex: 0 0 auto;
  width: 38px;
  height: 38px;
  color: #71717a;
  background: #fff;
  border: 1px solid #e4e4e7;
  border-radius: 10px;
  place-items: center;
}

.network-empty-state strong {
  display: block;
  color: #3f3f46;
  font-size: 13px;
}

.network-empty-state p {
  margin: 4px 0 0;
  font-size: 12px;
}

.network-empty-state.is-compact {
  min-height: 78px;
}

.network-editor {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.network-name-explainer {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 10px 12px;
  color: #1d4ed8;
  font-size: 11px;
  line-height: 1.5;
  background: #eff6ff;
  border: 1px solid #dbeafe;
  border-radius: 8px;
}

.network-option-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.network-option-grid :deep(.network-option.el-checkbox) {
  width: 100%;
  height: auto;
  min-height: 62px;
  box-sizing: border-box;
  align-items: flex-start;
  margin: 0;
  padding: 12px;
  border: 1px solid #e4e4e7;
  border-radius: 9px;
}

.network-option-grid :deep(.network-option.el-checkbox:hover),
.network-option-grid :deep(.network-option.el-checkbox.is-checked) {
  background: #f8fbff;
  border-color: #93c5fd;
}

.network-option-grid :deep(.el-checkbox__input) {
  margin-top: 3px;
}

.network-option-grid :deep(.el-checkbox__label) {
  min-width: 0;
  padding-left: 9px;
}

.network-option-copy {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 5px;
}

.network-option-copy strong {
  color: #27272a;
  font-size: 13px;
  line-height: 1.3;
}

@media (max-width: 720px) {
  .network-option-grid {
    grid-template-columns: 1fr;
  }

  .network-connection-row {
    grid-template-columns: 38px minmax(0, 1fr);
  }

  .network-connection-copy {
    align-items: flex-start;
    flex-direction: column;
    gap: 5px;
  }

  .network-driver {
    display: none;
  }
}
</style>
