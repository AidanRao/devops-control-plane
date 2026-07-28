<script setup lang="ts">
import { ElInputNumber, ElOption, ElTooltip } from 'element-plus'
import { Info } from 'lucide-vue-next'
import type { AgentInfo } from '@/entities/agent'
import type { ServiceEnvironment } from '@/entities/service'
import SettingsCard from './SettingsCard.vue'
import SettingsFormField from './SettingsFormField.vue'
import { UiInput, UiSelect } from '@/shared/ui'

defineProps<{
  service: ServiceEnvironment
  agents: AgentInfo[]
  editing: boolean
  saving: boolean
  form: {
    agentId: string
    containerBaseName: string
    remark: string
    memoryLimitMb: number
    cpuLimit: number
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
  <SettingsCard
    title="Machine"
    description="配置服务在当前环境运行的目标机器与资源限制。"
    footer-text="仅影响当前选中的服务环境"
    :editing="editing"
    :saving="saving"
    @edit="emit('edit')"
    @cancel="emit('cancel')"
    @save="emit('save')"
  >
    <div class="env-machine-form">
      <div class="env-machine-row env-machine-row--vertical">
        <SettingsFormField label="运行 Agent" wide>
          <template v-if="editing">
            <UiSelect v-model="form.agentId" filterable placeholder="选择运行 Agent">
              <ElOption v-for="agent in agents" :key="agent.device_id" :label="agent.remark || agent.device_id" :value="agent.device_id" />
            </UiSelect>
          </template>
          <div v-else class="env-machine-value">
            {{ agents.find(a => a.device_id === service.agent_id)?.remark || service.agent_id }}
          </div>
        </SettingsFormField>
      </div>
      <div class="env-machine-row env-machine-row--vertical">
        <SettingsFormField label="容器基础名" wide>
          <template v-if="editing">
            <UiInput v-model="form.containerBaseName" maxlength="200" placeholder="例如 billing-api" />
          </template>
          <div v-else class="env-machine-value env-machine-value--mono">
            {{ service.container_base_name }}
          </div>
        </SettingsFormField>
      </div>
      <div class="env-machine-row env-machine-row--vertical">
        <SettingsFormField label="备注" wide>
          <template v-if="editing">
            <UiInput v-model="form.remark" maxlength="100" placeholder="可选的环境说明" />
          </template>
          <div v-else class="env-machine-value">
            {{ service.remark || '-' }}
          </div>
        </SettingsFormField>
      </div>
      <div class="env-machine-row">
        <label class="env-machine-label">
          <span>最大内存（MB）</span>
          <ElTooltip content="容器可使用的最大内存，0 表示不限制">
            <Info :size="14" class="env-machine-info" />
          </ElTooltip>
        </label>
        <div class="env-machine-value-wrapper">
          <template v-if="editing">
            <ElInputNumber v-model="form.memoryLimitMb" :min="0" controls-position="right" placeholder="最大内存 MB" />
          </template>
          <div v-else class="env-machine-value">
            {{ service.memory_limit_mb > 0 ? `${service.memory_limit_mb} MB` : '不限制' }}
          </div>
        </div>
      </div>
      <div class="env-machine-row">
        <label class="env-machine-label">
          <span>最大 CPU</span>
          <ElTooltip content="容器可使用的最大 CPU 核数，0 表示不限制">
            <Info :size="14" class="env-machine-info" />
          </ElTooltip>
        </label>
        <div class="env-machine-value-wrapper">
          <template v-if="editing">
            <ElInputNumber v-model="form.cpuLimit" :min="0" :step="0.1" controls-position="right" placeholder="最大 CPU" />
          </template>
          <div v-else class="env-machine-value">
            {{ service.cpu_limit > 0 ? service.cpu_limit : '不限制' }}
          </div>
        </div>
      </div>
      <div class="env-machine-row">
        <label class="env-machine-label">
          <span>重启策略</span>
          <ElTooltip content="容器退出后的重启行为：always 始终重启；unless-stopped 除非手动停止；on-failure 仅在失败时重启；no 不重启">
            <Info :size="14" class="env-machine-info" />
          </ElTooltip>
        </label>
        <div class="env-machine-value-wrapper">
          <template v-if="editing">
            <UiSelect v-model="form.restartPolicy" placeholder="重启策略">
              <ElOption label="unless-stopped" value="unless-stopped" />
              <ElOption label="always" value="always" />
              <ElOption label="on-failure" value="on-failure" />
              <ElOption label="no" value="no" />
            </UiSelect>
          </template>
          <div v-else class="env-machine-value env-machine-value--mono">
            {{ service.restart_policy }}
          </div>
        </div>
      </div>
    </div>
  </SettingsCard>
</template>

<style scoped>
.env-machine-form {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.env-machine-row {
  display: flex;
  align-items: center;
  gap: 16px;
}

.env-machine-row--vertical {
  flex-direction: column;
  align-items: stretch;
}

.env-machine-label {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: 0 0 120px;
  font-size: 13px;
  font-weight: 500;
  color: #3f3f46;
}

.env-machine-info {
  color: #a1a1aa;
  cursor: help;
}

.env-machine-value-wrapper {
  flex: 1;
  max-width: 320px;
}

.env-machine-value {
  font-size: 14px;
  color: #18181b;
  padding: 10px 12px;
  background: #f4f4f5;
  border-radius: 8px;
  border: 1px solid #e4e4e7;
}

.env-machine-value--mono {
  font-family: "Geist Mono", ui-monospace, monospace;
}

.env-machine-value-wrapper :deep(.el-input__wrapper),
.env-machine-value-wrapper :deep(.el-select__wrapper),
.env-machine-value-wrapper :deep(.el-input-number) {
  box-sizing: border-box;
  height: 38px;
  min-height: 38px;
  border-radius: 8px;
  box-shadow: 0 0 0 1px #e4e4e7 inset;
}

.env-machine-value-wrapper :deep(.el-input__wrapper:hover),
.env-machine-value-wrapper :deep(.el-select__wrapper:hover),
.env-machine-value-wrapper :deep(.el-input-number:hover) {
  box-shadow: 0 0 0 1px #d4d4d8 inset;
}

@media (max-width: 640px) {
  .env-machine-row {
    flex-direction: column;
    align-items: stretch;
  }
  .env-machine-label {
    flex: none;
  }
  .env-machine-value-wrapper {
    max-width: none;
  }
}
</style>
