<script setup lang="ts">
import { DocumentCopy } from '@element-plus/icons-vue'
import type { Step } from './StepNode.vue'

defineProps<{
  step: Step | null
}>()

function copyToClipboard(text: string) {
  navigator.clipboard.writeText(text).then(() => {
    // 可以添加提示，但为了简洁暂时省略
  })
}
</script>

<template>
  <transition name="slide-down">
    <div v-if="step" class="detail-panel">
      <div class="detail-content">
        <!-- 执行时间 -->
        <div v-if="step.started_at || step.finished_at" class="detail-section">
          <div class="detail-label">执行时间</div>
          <div class="time-grid">
            <div class="time-item">
              <span class="time-label">开始时间</span>
              <span class="time-value">{{ step.started_at || '-' }}</span>
            </div>
            <div class="time-item">
              <span class="time-label">完成时间</span>
              <span class="time-value">{{ step.finished_at || '-' }}</span>
            </div>
          </div>
        </div>

        <!-- 命令 -->
        <div v-if="step.command" class="detail-section">
          <div class="detail-label">
            <span>执行的命令</span>
            <button class="copy-btn" @click.stop="copyToClipboard(step.command || '')">
              <DocumentCopy class="copy-icon" />
              <span>复制</span>
            </button>
          </div>
          <pre class="detail-text command-text">{{ step.command }}</pre>
        </div>

        <!-- 退出码 -->
        <div v-if="step.exit_code !== null && step.exit_code !== undefined" class="detail-section">
          <div class="detail-label">退出码</div>
          <div class="exit-code-display">
            <span class="exit-code" :class="{ 'is-error': step.exit_code !== 0 }">
              {{ step.exit_code }}
            </span>
            <span class="exit-hint">{{ step.exit_code === 0 ? '执行成功' : '执行失败' }}</span>
          </div>
        </div>

        <!-- 执行结果 -->
        <div v-if="step.stdout || step.stderr" class="detail-section">
          <div class="detail-label">
            <span>执行结果</span>
            <button
              class="copy-btn"
              @click.stop="copyToClipboard(step.stdout || step.stderr || '')"
            >
              <DocumentCopy class="copy-icon" />
              <span>复制</span>
            </button>
          </div>
          <pre class="detail-text log-text">{{ step.stdout || step.stderr }}</pre>
        </div>
      </div>
    </div>
  </transition>
</template>

<style scoped>
.detail-panel {
  margin-top: 20px;
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 12px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08);
  overflow: hidden;
}

.detail-content {
  padding: 24px;
}

.detail-section {
  margin-bottom: 24px;
}

.detail-section:last-child {
  margin-bottom: 0;
}

.detail-label {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 13px;
  font-weight: 600;
  color: #475569;
  margin-bottom: 12px;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.time-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.time-item {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 12px 14px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
}

.time-label {
  font-size: 12px;
  color: #64748b;
}

.time-value {
  font-family: 'JetBrains Mono', 'Fira Code', 'Consolas', monospace;
  font-size: 13px;
  line-height: 1.5;
  color: #0f172a;
  overflow-wrap: anywhere;
}

.copy-btn {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 6px 12px;
  border: 1px solid #e2e8f0;
  background: #f8fafc;
  border-radius: 6px;
  cursor: pointer;
  font-size: 12px;
  color: #64748b;
  transition: all 0.2s ease;
}

.copy-btn:hover {
  background: #f1f5f9;
  border-color: #cbd5e1;
  color: #475569;
}

.copy-icon {
  width: 14px;
  height: 14px;
}

.detail-text {
  padding: 16px;
  border-radius: 8px;
  font-family: 'JetBrains Mono', 'Fira Code', 'Consolas', monospace;
  font-size: 13px;
  line-height: 1.6;
  overflow-x: auto;
  white-space: pre-wrap;
  word-wrap: break-word;
  margin: 0;
}

.command-text {
  background: linear-gradient(135deg, #f8fafc 0%, #f1f5f9 100%);
  color: #334155;
  border: 1px solid #e2e8f0;
}

.exit-code-display {
  display: flex;
  align-items: center;
  gap: 12px;
}

.exit-code {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 48px;
  padding: 8px 16px;
  background: #f8fafc;
  border: 2px solid #e2e8f0;
  border-radius: 8px;
  font-size: 18px;
  font-weight: 700;
  font-family: 'JetBrains Mono', monospace;
}

.exit-code.is-error {
  background: #fef2f2;
  border-color: #fecaca;
  color: #dc2626;
}

.exit-hint {
  font-size: 13px;
  color: #64748b;
}

.log-text {
  background: #0f172a;
  color: #e2e8f0;
  border: 1px solid #1e293b;
  max-height: 400px;
  overflow-y: auto;
}

/* 展开动画 */
.slide-down-enter-active,
.slide-down-leave-active {
  transition: all 0.3s ease;
  transform-origin: top;
}

.slide-down-enter-from,
.slide-down-leave-to {
  opacity: 0;
  transform: scaleY(0.9) translateY(-10px);
}

/* 响应式设计 */
@media (max-width: 768px) {
  .detail-content {
    padding: 16px;
  }

  .detail-text {
    font-size: 12px;
  }

  .time-grid {
    grid-template-columns: 1fr;
  }
}
</style>
