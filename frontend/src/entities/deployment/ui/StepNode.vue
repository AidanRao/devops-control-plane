<script setup lang="ts">
import { computed } from 'vue'
import {
  CircleCheck,
  CircleClose,
  CirclePlus,
  Loading,
} from '@element-plus/icons-vue'

export interface Step {
  id: string
  name: string
  status: string
  exit_code?: number | null
  command?: string
  stdout?: string
  stderr?: string
  started_at?: string | null
  finished_at?: string | null
}

const props = defineProps<{
  step: Step
  index: number
  total: number
  isActive: boolean
}>()

const emit = defineEmits<{
  (e: 'click'): void
}>()

function statusType(status: string): 'success' | 'warning' | 'danger' | 'info' {
  if (status === 'Succeeded') return 'success'
  if (status === 'Failed' || status === 'Rejected') return 'danger'
  if (status === 'Running' || status === 'Pending') return 'warning'
  return 'info'
}

function statusIcon(status: string) {
  if (status === 'Succeeded') return CircleCheck
  if (status === 'Failed' || status === 'Rejected') return CircleClose
  if (status === 'Running') return Loading
  return CirclePlus
}

function handleClick() {
  emit('click')
}

const hasDetails = computed(() => {
  return Boolean(
    props.step.command ||
    props.step.exit_code !== null ||
    props.step.stdout ||
    props.step.stderr ||
    props.step.started_at ||
    props.step.finished_at
  )
})
</script>

<template>
  <div
    class="step-node"
    :class="{ active: isActive, clickable: hasDetails }"
    @click="hasDetails && handleClick()"
  >
    <!-- 连接线（右侧，除了最后一个） -->
    <div v-if="index < total - 1" class="connector-line"></div>

    <!-- 节点内容 -->
    <div class="node-content">
      <!-- 状态图标 -->
      <div
        class="status-icon-wrapper"
        :class="[`status-${statusType(step.status)}`, { 'is-running': step.status === 'Running' }]"
      >
        <component :is="statusIcon(step.status)" class="status-icon" />
      </div>

      <!-- 步骤信息 -->
      <div class="step-info">
        <div class="step-number">步骤 {{ index + 1 }}</div>
        <div class="step-name">{{ step.name }}</div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* 节点卡片 */
.step-node {
  position: relative;
  padding: 8px 10px;
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05);
  min-width: 160px;
}

.step-node.clickable {
  cursor: pointer;
}

.step-node.clickable:hover {
  border-color: #cbd5e1;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
}

.step-node.active {
  border-color: #3b82f6;
  box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.1);
}

/* 连接线 */
.connector-line {
  position: absolute;
  right: -20px;
  top: 50%;
  width: 20px;
  height: 2px;
  background: linear-gradient(90deg, #e2e8f0 0%, #cbd5e1 100%);
  z-index: 0;
}

/* 节点内容 */
.node-content {
  display: flex;
  align-items: center;
  gap: 8px;
  position: relative;
  z-index: 1;
}

/* 状态图标 */
.status-icon-wrapper {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  transition: all 0.3s ease;
}

.status-icon-wrapper.status-success {
  background: linear-gradient(135deg, #ecfdf5 0%, #d1fae5 100%);
  border: 1px solid #10b981;
}

.status-icon-wrapper.status-danger {
  background: linear-gradient(135deg, #fef2f2 0%, #fee2e2 100%);
  border: 1px solid #ef4444;
}

.status-icon-wrapper.status-warning {
  background: linear-gradient(135deg, #fffbeb 0%, #fef3c7 100%);
  border: 1px solid #f59e0b;
}

.status-icon-wrapper.status-info {
  background: linear-gradient(135deg, #eff6ff 0%, #dbeafe 100%);
  border: 1px solid #3b82f6;
}

.status-icon {
  width: 11px;
  height: 11px;
}

.status-icon-wrapper.status-success .status-icon {
  color: #10b981;
}

.status-icon-wrapper.status-danger .status-icon {
  color: #ef4444;
}

.status-icon-wrapper.status-warning .status-icon {
  color: #f59e0b;
}

.status-icon-wrapper.status-info .status-icon {
  color: #3b82f6;
}

.status-icon-wrapper.is-running {
  box-shadow: 0 0 0 2px rgba(245, 158, 11, 0.12);
}

.status-icon-wrapper.is-running .status-icon {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

/* 步骤信息 */
.step-info {
  flex: 1;
  min-width: 0;
}

.step-number {
  font-size: 9px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0;
  color: #64748b;
  margin-bottom: 2px;
}

.step-name {
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 响应式设计 */
@media (max-width: 768px) {
  .step-node {
    padding: 7px 9px;
    min-width: 145px;
  }

  .status-icon-wrapper {
    width: 18px;
    height: 18px;
  }

  .status-icon {
    width: 10px;
    height: 10px;
  }

  .step-name {
    font-size: 12px;
  }

  .connector-line {
    display: none;
  }
}
</style>
