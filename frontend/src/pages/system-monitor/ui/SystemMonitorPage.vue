<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { ElAlert, ElButton, ElEmpty, ElTable, ElTableColumn } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import { fetchTaskBacklog, type TaskBacklog } from '@/entities/system-monitor'
import { formatDateTime, formatRelative } from '@/shared/lib/time'

const backlog = ref<TaskBacklog | null>(null)
const loading = ref(false)
const error = ref('')
let refreshTimer: number | undefined

const taskTypeLabels: Record<string, string> = {
  'build-precheck': '构建预检',
  'deployment': '部署',
  'image-build': '镜像构建',
  'image-registry-sync': '镜像仓库同步',
  'resource-sampling': '资源采样',
}

function taskTypeLabel(type: string) {
  return taskTypeLabels[type] ?? type
}

async function load(showLoading = true) {
  if (loading.value) return
  if (showLoading) loading.value = true
  try {
    backlog.value = await fetchTaskBacklog()
    error.value = ''
  } catch (reason: any) {
    error.value = reason?.response?.data?.detail || reason?.message || '任务积压数据加载失败'
  } finally {
    if (showLoading) loading.value = false
  }
}

onMounted(() => {
  void load()
  refreshTimer = window.setInterval(() => void load(false), 10_000)
})

onBeforeUnmount(() => {
  if (refreshTimer !== undefined) window.clearInterval(refreshTimer)
})
</script>

<template>
  <div class="monitor-page">
    <header class="page-header">
      <div>
        <h1>系统监控</h1>
        <p>当前统一任务队列的积压概况</p>
      </div>
      <ElButton :icon="Refresh" :loading="loading" @click="() => load()">刷新</ElButton>
    </header>

    <ElAlert v-if="error" class="error-alert" :title="error" type="error" show-icon :closable="false" />

    <section v-if="backlog" class="metric-grid">
      <article class="metric-card metric-card-primary">
        <span>活跃任务</span>
        <strong>{{ backlog.active }}</strong>
      </article>
      <article class="metric-card">
        <span>待处理</span>
        <strong>{{ backlog.pending }}</strong>
      </article>
      <article class="metric-card">
        <span>运行中</span>
        <strong>{{ backlog.running }}</strong>
      </article>
      <article class="metric-card">
        <span>取消中</span>
        <strong>{{ backlog.cancelling }}</strong>
      </article>
    </section>

    <section v-if="backlog" class="panel">
      <div class="panel-header">
        <div>
          <h2>按任务类型</h2>
          <p v-if="backlog.oldestPendingAt">
            最早待处理任务：{{ formatRelative(backlog.oldestPendingAt) }}
            （{{ formatDateTime(backlog.oldestPendingAt) }}）
          </p>
          <p v-else>当前没有待处理任务</p>
        </div>
        <span class="updated-at">更新于 {{ formatDateTime(backlog.generatedAt) }}</span>
      </div>

      <ElTable v-if="backlog.byType.length" :data="backlog.byType" stripe>
        <ElTableColumn label="任务类型" min-width="180">
          <template #default="scope">{{ taskTypeLabel(scope.row.type) }}</template>
        </ElTableColumn>
        <ElTableColumn prop="pending" label="待处理" width="110" />
        <ElTableColumn prop="running" label="运行中" width="110" />
        <ElTableColumn prop="cancelling" label="取消中" width="110" />
        <ElTableColumn prop="active" label="活跃总数" width="110" />
      </ElTable>
      <ElEmpty v-else description="当前没有活跃任务" :image-size="72" />
    </section>
  </div>
</template>

<style scoped>
.monitor-page {
  box-sizing: border-box;
  min-height: 100%;
  padding: 24px;
}

.page-header,
.panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.page-header {
  margin-bottom: 20px;
}

h1,
h2,
p {
  margin: 0;
}

h1 {
  color: #0f172a;
  font-size: 24px;
  font-weight: 600;
}

h2 {
  color: #1e293b;
  font-size: 16px;
  font-weight: 600;
}

.page-header p,
.panel-header p,
.updated-at {
  margin-top: 5px;
  color: #94a3b8;
  font-size: 13px;
}

.error-alert {
  margin-bottom: 16px;
}

.metric-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
  margin-bottom: 20px;
}

.metric-card,
.panel {
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  background: #fff;
}

.metric-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 18px 20px;
  color: #64748b;
  font-size: 13px;
}

.metric-card strong {
  color: #0f172a;
  font-size: 28px;
  line-height: 1;
}

.metric-card-primary {
  border-color: #bfdbfe;
  background: #eff6ff;
}

.metric-card-primary strong {
  color: #2563eb;
}

.panel {
  padding: 20px;
}

.panel-header {
  margin-bottom: 16px;
}

@media (max-width: 900px) {
  .metric-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 560px) {
  .monitor-page {
    padding: 16px;
  }

  .metric-grid {
    grid-template-columns: 1fr;
  }

  .panel-header {
    align-items: flex-start;
    flex-direction: column;
  }
}
</style>
