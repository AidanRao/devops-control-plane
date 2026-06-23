<script setup lang="ts">
import { CircleCheck, CircleClose, CirclePlus, Refresh, DocumentCopy } from '@element-plus/icons-vue'
import { ElButton } from 'element-plus'

export interface FlowStep {
  name: string
  status: 'success' | 'failed' | 'pending' | 'running'
  error?: string
  duration?: string
}

const props = defineProps<{
  steps: FlowStep[]
}>()

const emit = defineEmits<{
  (e: 'view-build-log'): void
  (e: 'redeploy'): void
}>()

function statusIcon(status: FlowStep['status']) {
  switch (status) {
    case 'success': return CircleCheck
    case 'failed': return CircleClose
    case 'running': return Refresh
    default: return CirclePlus
  }
}

function statusClass(status: FlowStep['status']): string {
  return `step-${status}`
}
</script>

<template>
  <div class="deployment-flow">
    <div class="flow-header">
      <h3 class="flow-title">发布流程（最新一次）</h3>
      <div class="flow-actions">
        <ElButton :icon="DocumentCopy" size="small" @click="emit('view-build-log')">查看构建日志</ElButton>
        <ElButton type="primary" :icon="Refresh" size="small" @click="emit('redeploy')">重新部署</ElButton>
      </div>
    </div>

    <div class="flow-steps">
      <div
        v-for="(step, index) in steps"
        :key="index"
        class="flow-step"
        :class="statusClass(step.status)"
      >
        <div class="step-connector" v-if="index < steps.length - 1">
          <div class="connector-line" :class="{ active: index < steps.findIndex(s => s.status === 'failed' || s.status === 'pending') }"></div>
        </div>

        <div class="step-content">
          <div class="step-icon-wrap">
            <component :is="statusIcon(step.status)" class="step-icon" :class="{ spinning: step.status === 'running' }" />
          </div>
          <div class="step-info">
            <div class="step-name">{{ step.name }}</div>
            <div class="step-meta">
              <span class="step-status" :class="statusClass(step.status)">
                {{ step.status === 'success' ? '成功' : step.status === 'failed' ? '失败' : step.status === 'running' ? '运行中' : '未执行' }}
              </span>
              <span v-if="step.duration" class="step-duration">{{ step.duration }}</span>
            </div>
          </div>
        </div>

        <div v-if="step.status === 'failed' && step.error" class="step-error">
          <div class="error-header">错误信息</div>
          <pre class="error-content">{{ step.error }}</pre>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.deployment-flow {
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  padding: 16px;
}

.flow-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
}

.flow-title {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  color: #1f2937;
}

.flow-actions {
  display: flex;
  gap: 8px;
}

.flow-steps {
  display: flex;
  flex-direction: column;
  gap: 0;
}

.flow-step {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.step-connector {
  position: relative;
  height: 24px;
  margin-left: 15px;
}

.connector-line {
  position: absolute;
  top: 0;
  left: 0;
  width: 2px;
  height: 100%;
  background: #e5e7eb;
}

.connector-line.active {
  background: #10b981;
}

.step-content {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 0;
}

.step-icon-wrap {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.step-icon {
  width: 14px;
  height: 14px;
}

.step-icon.spinning {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

.step-success .step-icon-wrap {
  background: #ecfdf5;
  border: 1px solid #10b981;
}

.step-success .step-icon {
  color: #10b981;
}

.step-success .connector-line {
  background: #10b981;
}

.step-failed .step-icon-wrap {
  background: #fef2f2;
  border: 1px solid #ef4444;
}

.step-failed .step-icon {
  color: #ef4444;
}

.step-pending .step-icon-wrap {
  background: #f3f4f6;
  border: 1px solid #d1d5db;
}

.step-pending .step-icon {
  color: #9ca3af;
}

.step-running .step-icon-wrap {
  background: #fffbeb;
  border: 1px solid #f59e0b;
}

.step-running .step-icon {
  color: #f59e0b;
}

.step-info {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.step-name {
  font-size: 13px;
  font-weight: 500;
  color: #1f2937;
}

.step-meta {
  display: flex;
  align-items: center;
  gap: 12px;
}

.step-status {
  font-size: 12px;
}

.step-success .step-status {
  color: #10b981;
}

.step-failed .step-status {
  color: #ef4444;
}

.step-pending .step-status {
  color: #9ca3af;
}

.step-running .step-status {
  color: #f59e0b;
}

.step-duration {
  font-size: 12px;
  color: #9ca3af;
}

.step-error {
  margin-left: 40px;
  padding: 12px;
  background: #fef2f2;
  border: 1px solid #fecaca;
  border-radius: 6px;
  margin-bottom: 8px;
}

.error-header {
  font-size: 12px;
  font-weight: 600;
  color: #dc2626;
  margin-bottom: 6px;
}

.error-content {
  margin: 0;
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
  color: #b91c1c;
  white-space: pre-wrap;
  word-break: break-all;
}
</style>
