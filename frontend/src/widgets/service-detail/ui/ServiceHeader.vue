<script setup lang="ts">
import { ArrowLeft, Setting, More, Upload, Refresh, SwitchButton } from '@element-plus/icons-vue'
import { ElButton, ElTag } from 'element-plus'
import { useRouter } from 'vue-router'

const router = useRouter()

const props = withDefaults(defineProps<{
  serviceName: string
  serviceStatus: string
  serviceStatusDesc: string
  projectName: string
  projectId: string
  loading: boolean
  canRestart: boolean
  canStop: boolean
  canWrite?: boolean
}>(), { canWrite: true })

const emit = defineEmits<{
  (e: 'back'): void
  (e: 'deploy'): void
  (e: 'restart'): void
  (e: 'stop'): void
  (e: 'edit-config'): void
  (e: 'more'): void
}>()

function statusTagType(status: string): 'success' | 'warning' | 'danger' | 'info' {
  if (status === 'Running') return 'success'
  if (status === 'Not Found') return 'info'
  if (status === 'exited' || status === 'dead') return 'danger'
  return 'warning'
}

function statusText(status: string): string {
  const map: Record<string, string> = {
    'Not Found': 'Not Found',
    Running: '运行中',
    Succeeded: '成功',
    Failed: '失败',
    exited: '已退出',
    dead: '已死亡',
  }
  return map[status] || status
}
</script>

<template>
  <header class="service-header">
    <div class="header-left">
      <button class="back-btn" @click="emit('back')">
        <ArrowLeft class="back-icon" />
        <span>服务</span>
      </button>
      <span class="breadcrumb-separator">›</span>
      <router-link class="breadcrumb-link" :to="{ name: 'project-detail', params: { projectId: projectId } }">
        {{ projectName }}
      </router-link>
      <span class="breadcrumb-separator">›</span>
      <span class="service-name">{{ serviceName }}</span>
    </div>

    <div class="header-center">
      <h1 class="service-title">{{ serviceName }}</h1>
      <div class="service-status-row">
        <ElTag :type="statusTagType(serviceStatus)" size="small" class="status-tag">
          {{ statusText(serviceStatus) }}
        </ElTag>
        <span class="status-desc">{{ serviceStatusDesc }}</span>
      </div>
    </div>

    <div class="header-right">
      <ElButton
        v-if="canWrite"
        type="primary"
        :icon="Upload"
        :loading="loading"
        @click="emit('deploy')"
        class="btn-primary"
      >
        发布新版本
      </ElButton>
      <ElButton
        v-if="canWrite"
        :icon="Refresh"
        :loading="loading"
        :disabled="!canRestart"
        @click="emit('restart')"
        class="btn-secondary"
      >
        重启
      </ElButton>
      <ElButton
        v-if="canWrite"
        :icon="SwitchButton"
        :loading="loading"
        :disabled="!canStop"
        type="danger"
        plain
        @click="emit('stop')"
        class="btn-danger"
      >
        停止
      </ElButton>
      <ElButton
        v-if="canWrite"
        :icon="Setting"
        @click="emit('edit-config')"
        class="btn-secondary"
      >
        编辑配置
      </ElButton>
      <ElButton
        v-if="canWrite"
        :icon="More"
        @click="emit('more')"
        class="btn-more"
      />
    </div>
  </header>
</template>

<style scoped>
.service-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 24px;
  background: #ffffff;
  border-bottom: 1px solid #e5e7eb;
  gap: 24px;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  color: #64748b;
}

.back-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  background: none;
  border: none;
  border-radius: 6px;
  cursor: pointer;
  color: #64748b;
  transition: background 0.15s;
}

.back-btn:hover {
  background: #f3f4f6;
}

.back-icon {
  width: 16px;
  height: 16px;
}

.breadcrumb-separator {
  color: #9ca3af;
}

.breadcrumb-link {
  color: #2563eb;
  font-weight: 500;
  text-decoration: none;
}

.breadcrumb-link:hover {
  text-decoration: underline;
}

.service-name {
  color: #2563eb;
  font-weight: 500;
}

.header-center {
  flex: 1;
  text-align: center;
}

.service-title {
  margin: 0;
  font-size: 22px;
  font-weight: 600;
  color: #1f2937;
}

.service-status-row {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  margin-top: 4px;
}

.status-tag {
  font-size: 12px;
}

.status-desc {
  font-size: 13px;
  color: #64748b;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.btn-primary {
  padding: 8px 16px;
  font-size: 13px;
}

.btn-secondary {
  padding: 8px 16px;
  font-size: 13px;
  background: #f9fafb;
  color: #4b5563;
}

.btn-danger {
  padding: 8px 16px;
  font-size: 13px;
}

.btn-more {
  padding: 8px;
}

@media (max-width: 900px) {
  .service-header {
    flex-direction: column;
    align-items: flex-start;
    gap: 12px;
  }

  .header-center {
    text-align: left;
  }

  .service-status-row {
    justify-content: flex-start;
  }

  .header-right {
    flex-wrap: wrap;
  }
}
</style>
