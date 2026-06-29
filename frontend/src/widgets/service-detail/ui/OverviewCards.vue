<script setup lang="ts">
import { WarningFilled, Cloudy, Clock, Monitor } from '@element-plus/icons-vue'
import { ElTag } from 'element-plus'

const props = defineProps<{
  status: string
  statusDesc: string
  imageName: string
  imageRepository: string
  imageTag: string
  lastDeployTime: string
  accessAddress: string
}>()

const emit = defineEmits<{
  (e: 'view-logs'): void
  (e: 'configure-access'): void
}>()

function statusColor(status: string): string {
  if (status === 'Running') return '#10b981'
  if (status === 'Not Found') return '#9ca3af'
  if (status === 'Failed' || status === 'exited' || status === 'dead') return '#ef4444'
  return '#f59e0b'
}

function formatRepo(repo: string): string {
  if (repo.length <= 35) return repo
  return repo.slice(0, 18) + '...' + repo.slice(-14)
}
</script>

<template>
  <div class="overview-cards">
    <div class="overview-card status-card" :style="{ '--status-color': statusColor(status) }">
      <div class="card-icon-wrap status-icon">
        <WarningFilled class="card-icon" />
      </div>
      <div class="card-content">
        <div class="card-label">当前状态</div>
        <div class="card-value status-value">{{ status }}</div>
        <div class="card-desc">{{ statusDesc }}</div>
      </div>
      <button class="card-action" @click="emit('view-logs')">查看日志</button>
    </div>

    <div class="overview-card">
      <div class="card-icon-wrap image-icon">
        <Cloudy class="card-icon" />
      </div>
      <div class="card-content">
        <div class="card-label">镜像</div>
        <div class="card-value">{{ imageName }}</div>
        <div class="card-desc mono truncate">{{ formatRepo(imageRepository) }}</div>
        <ElTag v-if="imageTag" size="small" type="primary" class="image-tag">{{ imageTag }}</ElTag>
      </div>
    </div>

    <div class="overview-card">
      <div class="card-icon-wrap time-icon">
        <Clock class="card-icon" />
      </div>
      <div class="card-content">
        <div class="card-label">上次部署时间</div>
        <div class="card-value">{{ lastDeployTime || '—' }}</div>
        <div class="card-desc" v-if="!lastDeployTime">暂无部署记录</div>
      </div>
    </div>

    <div class="overview-card">
      <div class="card-icon-wrap access-icon">
        <Monitor class="card-icon" />
      </div>
      <div class="card-content">
        <div class="card-label">访问地址</div>
        <div class="card-value" v-if="accessAddress">{{ accessAddress }}</div>
        <div class="card-value no-access" v-else>未配置访问地址</div>
        <button v-if="!accessAddress" class="access-config" @click="emit('configure-access')">
          去配置 ›
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.overview-cards {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
}

.overview-card {
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  position: relative;
}

.status-card {
  border-left: 3px solid var(--status-color);
}

.card-icon-wrap {
  width: 36px;
  height: 36px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.card-icon {
  width: 18px;
  height: 18px;
}

.status-icon {
  background: rgba(156, 163, 175, 0.1);
}

.status-icon .card-icon {
  color: var(--status-color);
}

.image-icon {
  background: rgba(37, 99, 235, 0.1);
}

.image-icon .card-icon {
  color: #2563eb;
}

.time-icon {
  background: rgba(107, 114, 128, 0.1);
}

.time-icon .card-icon {
  color: #6b7280;
}

.access-icon {
  background: rgba(16, 185, 129, 0.1);
}

.access-icon .card-icon {
  color: #10b981;
}

.card-content {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.card-label {
  font-size: 12px;
  color: #64748b;
}

.card-value {
  font-size: 18px;
  font-weight: 600;
  color: #1f2937;
}

.status-value {
  color: var(--status-color);
}

.no-access {
  color: #9ca3af;
}

.card-desc {
  font-size: 12px;
  color: #9ca3af;
}

.mono {
  font-family: 'JetBrains Mono', monospace;
}

.truncate {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.image-tag {
  margin-top: 4px;
  align-self: flex-start;
}

.card-action {
  align-self: flex-start;
  padding: 4px 10px;
  background: rgba(239, 68, 68, 0.1);
  color: #ef4444;
  border: none;
  border-radius: 4px;
  font-size: 12px;
  cursor: pointer;
  transition: background 0.15s;
}

.card-action:hover {
  background: rgba(239, 68, 68, 0.15);
}

.access-config {
  align-self: flex-start;
  padding: 4px 0;
  background: none;
  color: #2563eb;
  border: none;
  font-size: 12px;
  cursor: pointer;
}

.access-config:hover {
  text-decoration: underline;
}

@media (max-width: 1200px) {
  .overview-cards {
    grid-template-columns: repeat(3, 1fr);
  }
}

@media (max-width: 768px) {
  .overview-cards {
    grid-template-columns: repeat(2, 1fr);
  }
}

@media (max-width: 480px) {
  .overview-cards {
    grid-template-columns: 1fr;
  }
}
</style>
