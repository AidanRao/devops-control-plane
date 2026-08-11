<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch, computed } from 'vue'
import { useRouter } from 'vue-router'
import {
  ElButton,
  ElDescriptions,
  ElDescriptionsItem,
  ElTag,
} from 'element-plus'
import { ArrowLeft, Refresh } from '@element-plus/icons-vue'
import { fetchImageBuild, type ImageBuild } from '@/entities/image-build'
import StepDetailPanel from '@/entities/deployment/ui/StepDetailPanel.vue'
import StepNode from '@/entities/deployment/ui/StepNode.vue'
import WorkflowDetailSkeleton from '@/entities/deployment/ui/WorkflowDetailSkeleton.vue'
import { useWorkflowExecution } from '@/entities/workflow'

const props = defineProps<{ buildId: string }>()
const router = useRouter()
const build = ref<ImageBuild | null>(null)
const loading = ref(false)
const loaded = ref(false)
const initialLoading = computed(() => !loaded.value)
const activeStepIndex = ref<number | null>(null)
const workflow = useWorkflowExecution(() => build.value?.workflow_run_id || null)
const workflowSteps = computed(() => workflow.nodes.value.map(node => ({
  id: node.id,
  name: node.key,
  status: node.status,
  exit_code: node.status === 'Succeeded' ? 0 : node.status === 'Failed' ? 1 : null,
  stdout: workflow.nodeLog(node),
  stderr: node.error_message || '',
  started_at: node.started_at,
  finished_at: node.finished_at,
})))
let pollingTimer: number | undefined

function isActiveStatus(status: string): boolean {
  return status === 'Pending' || status === 'Running'
}

function stopPolling() {
  if (pollingTimer !== undefined) {
    window.clearInterval(pollingTimer)
    pollingTimer = undefined
  }
}

function syncPolling() {
  if (build.value && isActiveStatus(build.value.status)) {
    if (pollingTimer === undefined) {
      pollingTimer = window.setInterval(() => {
        void load(false).catch(stopPolling)
      }, 2000)
    }
    return
  }
  stopPolling()
}

async function load(showLoading = true) {
  if (loading.value) return
  if (showLoading) loading.value = true
  try {
    build.value = await fetchImageBuild(props.buildId)
    syncPolling()
  } finally {
    if (showLoading) loading.value = false
    loaded.value = true
  }
}

function statusType(status: string): 'success' | 'warning' | 'danger' | 'info' {
  if (status === 'Succeeded') return 'success'
  if (status === 'Failed' || status === 'Rejected') return 'danger'
  if (status === 'Running' || status === 'Pending') return 'warning'
  return 'info'
}

function goBack() {
  if (build.value) {
    router.push({
      name: 'service-overview',
      params: {
        projectId: build.value.project_id,
        serviceId: build.value.service_id,
      },
    })
    return
  }
  router.push({ name: 'projects' })
}

function handleStepClick(index: number) {
  activeStepIndex.value = activeStepIndex.value === index ? null : index
}

const activeStep = computed(() => {
  if (activeStepIndex.value === null) return null
  return workflowSteps.value[activeStepIndex.value] || null
})

onMounted(load)
watch(
  () => props.buildId,
  () => {
    stopPolling()
    build.value = null
    loaded.value = false
    void load()
  },
)
onBeforeUnmount(stopPolling)
</script>

<template>
  <div class="image-build-detail">
    <header class="page-header">
      <button class="back-btn" @click="goBack">
        <ArrowLeft class="back-icon" />
        <span>返回</span>
      </button>
      <div class="title-block">
        <h1>构建详情</h1>
        <div class="subhead">{{ build?.resolved_image || props.buildId }}</div>
      </div>
      <el-button :icon="Refresh" :loading="loading" @click="() => load()">刷新</el-button>
    </header>

    <WorkflowDetailSkeleton v-if="initialLoading" aria-busy="true" />

    <template v-else>
    <section v-if="build" class="panel">
      <div class="summary-row">
        <el-tag :type="statusType(build.status)" effect="dark">{{ build.status }}</el-tag>
      </div>
      <el-descriptions :column="2" border size="small">
        <el-descriptions-item label="镜像">{{ build.resolved_image }}</el-descriptions-item>
        <el-descriptions-item label="Tag">{{ build.image_tag }}</el-descriptions-item>
        <el-descriptions-item label="构建号">{{ build.build_number > 0 ? `#${build.build_number}` : '-' }}</el-descriptions-item>
        <el-descriptions-item label="Commit">{{ build.commit_sha ? build.commit_sha.slice(0, 7) : '-' }}</el-descriptions-item>
        <el-descriptions-item label="触发来源">{{ build.trigger_type || 'Manual' }}</el-descriptions-item>
        <el-descriptions-item label="Delivery">
          <ElButton
            v-if="build.delivery_run_id"
            link
            type="primary"
            @click="router.push({
              name: 'service-delivery',
              params: { projectId: build.project_id, serviceId: build.service_id },
            })"
          >
            查看自动部署
          </ElButton>
          <span v-else>-</span>
        </el-descriptions-item>
        <el-descriptions-item label="分支">{{ build.git_branch }}</el-descriptions-item>
        <el-descriptions-item label="Build Machine">{{ build.agent_id }}</el-descriptions-item>
        <el-descriptions-item label="Git 仓库">{{ build.git_repository }}</el-descriptions-item>
        <el-descriptions-item label="构建目录">{{ build.build_context_dir }}</el-descriptions-item>
        <el-descriptions-item label="开始">{{ build.started_at || '-' }}</el-descriptions-item>
        <el-descriptions-item label="结束">{{ build.finished_at || '-' }}</el-descriptions-item>
      </el-descriptions>
    </section>

    <section class="panel">
      <div class="panel-title">执行步骤</div>
      <div v-if="workflowSteps.length > 0" class="steps-wrapper">
        <div class="steps-scroll-container">
          <div class="steps-grid">
            <StepNode
              v-for="(step, index) in workflowSteps"
              :key="step.id"
              :step="step"
              :index="index"
              :total="workflowSteps.length"
              :is-active="activeStepIndex === index"
              @click="handleStepClick(index)"
            />
          </div>
        </div>
        <StepDetailPanel :step="activeStep" />
      </div>
      <div v-else class="empty-state">
        <div class="empty-icon">📋</div>
        <div class="empty-text">暂无执行步骤</div>
      </div>
    </section>
    </template>
  </div>
</template>

<style scoped>
.image-build-detail {
  min-height: 100%;
  padding: 24px;
  box-sizing: border-box;
  background: #f8fafc;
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
  transition: all 0.2s ease;
}
.back-btn:hover {
  border-color: #cbd5e1;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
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
  font-weight: 700;
  color: #0f172a;
}
.subhead {
  margin-top: 4px;
  font-size: 13px;
  color: #64748b;
  overflow-wrap: anywhere;
}
.panel {
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 12px;
  padding: 20px;
  margin-bottom: 20px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05);
}
.panel-title {
  font-size: 14px;
  font-weight: 600;
  color: #475569;
  margin-bottom: 16px;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}
.summary-row {
  margin-bottom: 12px;
}
.steps-wrapper {
  display: flex;
  flex-direction: column;
  gap: 0;
}
.steps-scroll-container {
  overflow-x: auto;
  overflow-y: hidden;
  padding-bottom: 8px;
  margin-bottom: 20px;
}
.steps-grid {
  display: flex;
  gap: 16px;
  min-width: max-content;
}
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 48px 24px;
  color: #94a3b8;
}
.empty-icon {
  font-size: 48px;
  margin-bottom: 12px;
  opacity: 0.5;
}
.empty-text {
  font-size: 14px;
  font-weight: 500;
}
@media (max-width: 900px) {
  .page-header {
    grid-template-columns: 1fr;
    gap: 12px;
  }
}
</style>
