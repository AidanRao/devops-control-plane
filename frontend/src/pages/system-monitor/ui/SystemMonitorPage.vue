<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElAlert, ElButton, ElEmpty, ElTable, ElTableColumn } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import { fetchWorkflowBacklog, type WorkflowBacklog } from '@/entities/system-monitor'
import { formatDateTime, formatRelative } from '@/shared/lib/time'
import { UiSkeleton } from '@/shared/ui'

const backlog = ref<WorkflowBacklog | null>(null)
const loading = ref(false)
const loaded = ref(false)
const error = ref('')
const initialLoading = computed(() => !loaded.value)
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
    backlog.value = await fetchWorkflowBacklog()
    error.value = ''
  } catch (reason: any) {
    error.value = reason?.response?.data?.detail || reason?.message || '任务积压数据加载失败'
  } finally {
    if (showLoading) loading.value = false
    loaded.value = true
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
        <p>当前工作流执行队列的积压概况</p>
      </div>
      <ElButton :icon="Refresh" :loading="loading" @click="() => load()">刷新</ElButton>
    </header>

    <ElAlert v-if="error" class="error-alert" :title="error" type="error" show-icon :closable="false" />

    <section v-if="initialLoading" class="metric-grid" aria-busy="true" aria-label="正在加载系统监控指标">
      <article v-for="card in 4" :key="card" class="metric-card" aria-hidden="true">
        <UiSkeleton width="44%" />
        <UiSkeleton width="32%" height="34px" />
      </article>
    </section>
    <section v-else-if="backlog" class="metric-grid">
      <article class="metric-card metric-card-primary">
        <span>活跃工作流</span>
        <strong>{{ backlog.active }}</strong>
      </article>
      <article class="metric-card">
        <span>排队中</span>
        <strong>{{ backlog.queued }}</strong>
      </article>
      <article class="metric-card">
        <span>运行中</span>
        <strong>{{ backlog.running }}</strong>
      </article>
      <article class="metric-card">
        <span>等待中</span>
        <strong>{{ backlog.waiting }}</strong>
      </article>
    </section>

    <section v-if="initialLoading" class="panel monitor-table-skeleton" aria-hidden="true">
      <div class="panel-header">
        <div class="monitor-table-skeleton__heading"><UiSkeleton width="136px" /><UiSkeleton width="220px" /></div>
        <UiSkeleton width="150px" />
      </div>
      <div v-for="row in 5" :key="row" class="monitor-table-skeleton__row">
        <UiSkeleton :width="row % 2 ? '58%' : '74%'" />
        <UiSkeleton v-for="cell in 4" :key="cell" width="52%" />
      </div>
    </section>
    <section v-else-if="backlog" class="panel">
      <div class="panel-header">
        <div>
          <h2>按工作流类型</h2>
          <p v-if="backlog.oldestQueuedAt">
            最早排队工作流：{{ formatRelative(backlog.oldestQueuedAt) }}
            （{{ formatDateTime(backlog.oldestQueuedAt) }}）
          </p>
          <p v-else>当前没有排队工作流</p>
        </div>
        <span class="updated-at">更新于 {{ formatDateTime(backlog.generatedAt) }}</span>
      </div>

      <ElTable v-if="backlog.byType.length" :data="backlog.byType" stripe>
        <ElTableColumn label="工作流类型" min-width="180">
          <template #default="scope">{{ taskTypeLabel(scope.row.type) }}</template>
        </ElTableColumn>
        <ElTableColumn prop="queued" label="排队中" width="110" />
        <ElTableColumn prop="running" label="运行中" width="110" />
        <ElTableColumn prop="waiting" label="等待中" width="110" />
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
.monitor-table-skeleton { padding: 18px 20px; }
.monitor-table-skeleton__heading { display: grid; gap: 8px; }
.monitor-table-skeleton__row {
  display: grid;
  grid-template-columns: minmax(180px, 1fr) repeat(4, 110px);
  gap: 16px;
  align-items: center;
  min-height: 48px;
  border-bottom: 1px solid #eef2f7;
}
.monitor-table-skeleton__row:first-of-type { margin-top: 16px; border-top: 1px solid #eef2f7; }
.monitor-table-skeleton__row:last-child { border-bottom: 0; }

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
