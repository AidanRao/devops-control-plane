<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  ElButton,
  ElDescriptions,
  ElDescriptionsItem,
  ElEmpty,
  ElTable,
  ElTableColumn,
  ElTag,
} from 'element-plus'
import { ArrowLeft, Refresh } from '@element-plus/icons-vue'
import { fetchDeployment, type Deployment, type DeploymentStep } from '@/api/deployments'

const props = defineProps<{ deploymentId: string }>()
const router = useRouter()
const deployment = ref<Deployment | null>(null)
const loading = ref(false)

async function load() {
  loading.value = true
  try {
    deployment.value = await fetchDeployment(props.deploymentId)
  } finally {
    loading.value = false
  }
}

function statusType(status: string): 'success' | 'warning' | 'danger' | 'info' {
  if (status === 'Succeeded') return 'success'
  if (status === 'Failed' || status === 'Rejected') return 'danger'
  if (status === 'Running' || status === 'Pending') return 'warning'
  return 'info'
}

function goBack() {
  if (deployment.value) {
    router.push({
      name: 'service-detail',
      params: {
        projectId: deployment.value.project_id,
        serviceId: deployment.value.service_id,
      },
    })
    return
  }
  router.push({ name: 'projects' })
}

onMounted(load)
watch(() => props.deploymentId, load)
</script>

<template>
  <div class="deployment-detail">
    <header class="page-header">
      <button class="back-btn" @click="goBack">
        <ArrowLeft class="back-icon" />
        <span>返回</span>
      </button>
      <div class="title-block">
        <h1>部署详情</h1>
        <div class="subhead">{{ deployment?.resolved_image || props.deploymentId }}</div>
      </div>
      <el-button :icon="Refresh" :loading="loading" @click="load">刷新</el-button>
    </header>

    <section v-if="deployment" class="panel">
      <div class="summary-row">
        <el-tag :type="statusType(deployment.status)" effect="dark">{{ deployment.status }}</el-tag>
      </div>
      <el-descriptions :column="2" border size="small">
        <el-descriptions-item label="镜像">{{ deployment.resolved_image }}</el-descriptions-item>
        <el-descriptions-item label="Tag">{{ deployment.image_tag }}</el-descriptions-item>
        <el-descriptions-item label="容器">{{ deployment.container_name }}</el-descriptions-item>
        <el-descriptions-item label="Agent">{{ deployment.target_agent_id }}</el-descriptions-item>
        <el-descriptions-item label="开始">{{ deployment.started_at || '-' }}</el-descriptions-item>
        <el-descriptions-item label="结束">{{ deployment.finished_at || '-' }}</el-descriptions-item>
      </el-descriptions>
    </section>

    <section class="panel">
      <div class="panel-title">步骤</div>
      <el-table
        :data="deployment?.steps ?? []"
        v-loading="loading"
        size="small"
        stripe
        border
        empty-text=" "
      >
        <template #empty>
          <el-empty description="暂无步骤" :image-size="72" />
        </template>
        <el-table-column label="状态" width="110">
          <template #default="{ row }: { row: DeploymentStep }">
            <el-tag size="small" :type="statusType(row.status)">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="name" label="步骤" min-width="180" />
        <el-table-column prop="exit_code" label="退出码" width="90" />
        <el-table-column prop="command" label="命令" min-width="360" show-overflow-tooltip />
      </el-table>
    </section>

    <section v-if="deployment" class="log-grid">
      <div v-for="step in deployment.steps" :key="step.id" class="log-panel">
        <div class="log-title">
          <span>{{ step.name }}</span>
          <el-tag size="small" :type="statusType(step.status)">{{ step.status }}</el-tag>
        </div>
        <pre v-if="step.command" class="command">{{ step.command }}</pre>
        <pre class="log">{{ step.stdout || step.stderr || '-' }}</pre>
      </div>
    </section>
  </div>
</template>

<style scoped>
.deployment-detail {
  min-height: 100%;
  padding: 24px;
  box-sizing: border-box;
}
.page-header {
  display: grid;
  grid-template-columns: auto 1fr auto;
  align-items: center;
  gap: 16px;
  margin-bottom: 18px;
}
.back-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 12px 7px 9px;
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 999px;
  color: #334155;
  cursor: pointer;
}
.back-icon {
  width: 16px;
  height: 16px;
}
.title-block {
  min-width: 0;
}
h1 {
  margin: 0;
  font-size: 22px;
  color: #0f172a;
}
.subhead {
  margin-top: 4px;
  font-size: 13px;
  color: #64748b;
  overflow-wrap: anywhere;
}
.panel,
.log-panel {
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  padding: 14px;
  margin-bottom: 16px;
}
.panel-title {
  font-size: 13px;
  color: #64748b;
  margin-bottom: 10px;
}
.summary-row {
  margin-bottom: 12px;
}
.log-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}
.log-panel {
  margin-bottom: 0;
  min-width: 0;
}
.log-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
  font-size: 13px;
  color: #334155;
}
.command,
.log {
  margin: 0;
  padding: 10px;
  border-radius: 6px;
  overflow: auto;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
}
.command {
  background: #f8fafc;
  color: #334155;
  margin-bottom: 8px;
}
.log {
  min-height: 70px;
  background: #0f172a;
  color: #e2e8f0;
}
@media (max-width: 900px) {
  .page-header,
  .log-grid {
    grid-template-columns: 1fr;
  }
}
</style>
