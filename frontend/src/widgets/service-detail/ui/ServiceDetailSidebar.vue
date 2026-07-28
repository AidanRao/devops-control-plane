<script setup lang="ts">
import { computed } from 'vue'
import { DocumentCopy } from '@element-plus/icons-vue'
import { ElTag, ElButton, ElTable, ElTableColumn } from 'element-plus'
import { notify } from '@/shared/lib/uiFeedback'
import type { ImageBuild } from '@/entities/image-build'
import type { DockerService } from '@/entities/service'

const props = defineProps<{
  service: DockerService | null
  imageBuilds: ImageBuild[]
}>()

const emit = defineEmits<{
  (e: 'edit-config'): void
  (e: 'copy-image'): void
  (e: 'access-service'): void
  (e: 'delete-service'): void
  (e: 'view-all-builds'): void
}>()

const production = computed(() => props.service?.environments.find((item) => item.environment_name === 'production') ?? null)
const productionBranchRule = computed(() => {
  const tracking = production.value?.branch_tracking
  if (!tracking?.enabled || !tracking.branches.length) return '-'
  const branches = tracking.branches.join(', ')
  if (tracking.operator === 'is_not') return `非 ${branches}`
  if (tracking.operator === 'not_in') return `排除 ${branches}`
  return branches
})

function statusType(status: string): 'success' | 'warning' | 'danger' | 'info' {
  if (status === 'Succeeded') return 'success'
  if (status === 'Failed' || status === 'Rejected') return 'danger'
  if (status === 'Running' || status === 'Pending') return 'warning'
  return 'info'
}

async function handleCopyImage() {
  if (!props.service?.image_repository) return
  try {
    await navigator.clipboard.writeText(props.service.image_repository)
    notify.success('镜像地址已复制')
  } catch {
    notify.error('复制失败')
  }
}

async function handleCopyGitRepo() {
  if (!props.service?.build.github_repository_full_name) return
  try {
    await navigator.clipboard.writeText(props.service.build.github_repository_full_name)
    notify.success('代码仓库地址已复制')
  } catch {
    notify.error('复制失败')
  }
}

function envCount() {
  return production.value?.env.length ?? 0
}

function volumeCount() {
  return production.value?.volumes.length ?? 0
}

function hasHealthCheck() {
  return props.service?.health_check.enabled ?? false
}
</script>

<template>
  <aside class="service-sidebar">
    <div class="sidebar-card">
      <div class="card-header">
        <span class="card-title">基础信息</span>
      </div>
      <div class="info-grid">
        <div class="info-item">
          <span class="info-label">容器名称</span>
          <span class="info-value mono">{{ production?.container_name || '-' }}</span>
        </div>
        <div class="info-item">
          <span class="info-label">镜像仓库</span>
          <div class="info-value-wrap">
            <span class="info-value mono wrap-anywhere">{{ service?.image_repository || '-' }}</span>
            <el-button
              v-if="service?.image_repository"
              :icon="DocumentCopy"
              class="copy-button"
              size="small"
              text
              aria-label="复制镜像仓库"
              @click="handleCopyImage"
            />
          </div>
        </div>
        <div class="info-item">
          <span class="info-label">镜像标签</span>
          <div class="tag-wrap">
            <el-tag size="small" type="primary">{{ service?.build.enabled ? 'latest' : '-' }}</el-tag>
          </div>
        </div>
        <div class="info-item">
          <span class="info-label">代码仓库</span>
          <div class="info-value-wrap">
            <span class="info-value mono wrap-anywhere">{{ service?.build.github_repository_full_name || '-' }}</span>
            <el-button
              v-if="service?.build.github_repository_full_name"
              :icon="DocumentCopy"
              class="copy-button"
              size="small"
              text
              aria-label="复制代码仓库"
              @click="handleCopyGitRepo"
            />
          </div>
        </div>
        <div class="info-item">
          <span class="info-label">Production 分支规则</span>
          <div class="tag-wrap">
            <el-tag size="small" type="primary">{{ productionBranchRule }}</el-tag>
          </div>
        </div>
      </div>
    </div>

    <div class="sidebar-card">
      <div class="card-header">
        <span class="card-title">运行配置</span>
      </div>
      <div class="sidebar-config-list">
        <div class="sidebar-config-row" @click="emit('edit-config')">
          <span class="sidebar-config-label">环境变量</span>
          <span class="sidebar-config-value">{{ envCount() }} 个</span>
          <span class="sidebar-config-arrow">›</span>
        </div>
        <div class="sidebar-config-row" @click="emit('edit-config')">
          <span class="sidebar-config-label">挂载卷</span>
          <span class="sidebar-config-value">{{ volumeCount() }} 个</span>
          <span class="sidebar-config-arrow">›</span>
        </div>
        <div class="sidebar-config-row" @click="emit('edit-config')">
          <span class="sidebar-config-label">网络模式</span>
          <span class="sidebar-config-value">
            {{ service?.networks.length ? service.networks.map(network => network.name).join(', ') : '-' }}
          </span>
          <span class="sidebar-config-arrow">›</span>
        </div>
        <div class="sidebar-config-row" @click="emit('edit-config')">
          <span class="sidebar-config-label">资源限制</span>
          <span class="sidebar-config-value">
            {{ production && (production.memory_limit_mb || production.cpu_limit) ? `${production.memory_limit_mb || '不限'} MB / ${production.cpu_limit || '不限'} CPU` : '-' }}
          </span>
          <span class="sidebar-config-arrow">›</span>
        </div>
        <div class="sidebar-config-row" @click="emit('edit-config')">
          <span class="sidebar-config-label">重启策略</span>
          <span class="sidebar-config-value">{{ production?.restart_policy || '-' }}</span>
          <span class="sidebar-config-arrow">›</span>
        </div>
        <div class="sidebar-config-row" @click="emit('edit-config')">
          <span class="sidebar-config-label">健康检查</span>
          <span class="sidebar-config-value">{{ hasHealthCheck() ? '已配置' : '未配置' }}</span>
          <span class="sidebar-config-arrow">›</span>
        </div>
      </div>
    </div>

    <div class="sidebar-card">
      <div class="card-header">
        <span class="card-title">最近构建</span>
        <button class="view-all-btn" @click="emit('view-all-builds')">查看全部 ›</button>
      </div>
      <el-table v-if="imageBuilds.length" :data="imageBuilds.slice(0, 4)" size="small" class="build-table">
        <el-table-column prop="image_tag" label="镜像标签" min-width="120" show-overflow-tooltip />
        <el-table-column label="状态" width="80">
          <template #default="{ row }">
            <el-tag size="small" :type="statusType(row.status)">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="构建时间" width="130" />
      </el-table>
      <div v-else class="empty-build">暂无构建记录</div>
    </div>
  </aside>
</template>

<style scoped>
.service-sidebar {
  display: flex;
  flex-direction: column;
  gap: 16px;
  width: 100%;
  min-height: 0;
  flex-shrink: 0;
}

.sidebar-card {
  flex-shrink: 0;
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  padding: 16px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 14px;
}

.card-title {
  font-size: 14px;
  font-weight: 600;
  color: #1f2937;
}

.view-all-btn {
  font-size: 12px;
  color: #2563eb;
  background: none;
  border: none;
  cursor: pointer;
  padding: 0;
}

.view-all-btn:hover {
  text-decoration: underline;
}

.info-grid {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.info-item {
  display: grid;
  grid-template-columns: 64px minmax(0, 1fr);
  align-items: baseline;
  gap: 10px;
}

.info-label {
  line-height: 1.45;
  font-size: 12px;
  color: #64748b;
}

.info-value {
  min-width: 0;
  line-height: 1.45;
  font-size: 13px;
  color: #1f2937;
}

.info-value-wrap {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 24px;
  align-items: start;
  gap: 6px;
  min-width: 0;
}

.wrap-anywhere {
  overflow-wrap: anywhere;
  word-break: break-word;
  line-height: 1.45;
}

.mono {
  font-family: var(--app-font-mono);
  font-size: 12px;
}

.copy-button {
  width: 24px;
  height: 24px;
  padding: 0;
}

.tag-wrap {
  display: inline-flex;
  align-items: center;
}

.sidebar-config-list {
  display: flex;
  flex-direction: column;
}

.sidebar-config-row {
  display: grid;
  grid-template-columns: 88px minmax(0, 1fr) 16px;
  align-items: center;
  gap: 8px;
  min-height: 28px;
  padding: 0;
  border-bottom: 1px solid #f3f4f6;
  cursor: pointer;
  transition: background 0.15s;
}

.sidebar-config-row:last-child {
  border-bottom: none;
}

.sidebar-config-row:hover {
  background: #f9fafb;
}

.sidebar-config-label {
  font-size: 13px;
  color: #4b5563;
}

.sidebar-config-value {
  min-width: 0;
  overflow: hidden;
  text-align: right;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
  color: #1f2937;
  font-weight: 500;
}

.sidebar-config-arrow {
  text-align: right;
  font-size: 14px;
  color: #9ca3af;
}

.build-table {
  margin-top: 4px;
}

.empty-build {
  text-align: center;
  padding: 24px 0;
  color: #9ca3af;
  font-size: 13px;
}

.action-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}

.action-btn {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 12px 8px;
  background: #f9fafb;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.15s;
  font-size: 12px;
  color: #4b5563;
}

.action-btn:hover {
  background: #f3f4f6;
  border-color: #d1d5db;
}

.action-btn.danger {
  background: #fef2f2;
  border-color: #fecaca;
  color: #dc2626;
}

.action-btn.danger:hover {
  background: #fee2e2;
  border-color: #fca5a5;
}

.action-icon {
  width: 16px;
  height: 16px;
}
</style>
