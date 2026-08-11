<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElButton, ElCollapse, ElCollapseItem } from 'element-plus'
import {
  ArrowLeft,
  Box,
  CheckCircle2,
  CircleAlert,
  Clock3,
  GitBranch,
  GitCommitHorizontal,
  LoaderCircle,
  MoreHorizontal,
  RefreshCcw,
  RefreshCw,
  Server,
  Settings2,
  Trash2,
} from 'lucide-vue-next'
import {
  deleteDeliveryRecord,
  fetchDeliveryRecord,
  type DeliveryRecordDetail,
  type DeliveryRecordStatus,
} from '@/entities/delivery'
import DeliveryRedeployModal from '@/features/delivery-actions/ui/DeliveryRedeployModal.vue'
import WorkflowStepList from './WorkflowStepList.vue'
import { fetchAgents, type AgentInfo } from '@/entities/agent'
import { fetchProject, hasProjectPermission, type Project } from '@/entities/project'
import { useWorkflowExecution, type WorkflowNodeRun } from '@/entities/workflow'
import {
  imageAddress,
  machineDisplayName,
  orderWorkflowNodes,
} from '../model/deliveryDetail'
import { getErrorMessage } from '@/shared/lib/errors'
import {
  shortCommitSha,
  githubCommitUrl,
  githubBranchUrl,
  githubRepositoryUrl,
} from '@/shared/lib/githubLinks'
import { formatDateTime } from '@/shared/lib/time'
import { confirm, notify } from '@/shared/lib/uiFeedback'
import {
  UiEnvironmentBadge,
  UiMenu,
  UiMenuItem,
  UiSkeleton,
} from '@/shared/ui'

const props = defineProps<{ deliveryTargetId: string }>()
const router = useRouter()
const record = ref<DeliveryRecordDetail | null>(null)
const project = ref<Project | null>(null)
const machines = ref<AgentInfo[]>([])
const loading = ref(false)
const loaded = ref(false)
const initialLoading = computed(() => !loaded.value)
const actionBusy = ref(false)
const redeployOpen = ref(false)
const expanded = ref<string[]>([])
let pollingTimer: number | undefined
let loadGeneration = 0
const workflow = useWorkflowExecution(
  () => record.value?.workflow_run_id || null,
)
const buildWorkflowNodes = computed(() => workflow.runs.value
  .filter(run => run.type === 'image-build')
  .flatMap(run => orderWorkflowNodes(run.nodes)))
const deploymentWorkflowNodes = computed(() => workflow.runs.value
  .filter(run => run.type === 'deployment')
  .flatMap(run => orderWorkflowNodes(run.nodes)))

const serviceSnapshot = computed(() => record.value?.snapshot.service ?? {})
const environmentSnapshot = computed(() => record.value?.snapshot.environment ?? {})
const buildSnapshot = computed<Record<string, any>>(
  () => serviceSnapshot.value.build ?? {},
)
const githubRepositoryFullName = computed(
  () => (buildSnapshot.value.github_repository_full_name as string) || '',
)
const healthSnapshot = computed<Record<string, any>>(
  () => serviceSnapshot.value.health_check ?? {},
)
const githubUser = computed(() => (
  record.value?.source.type === 'git'
    ? record.value.source.github_metadata.github_user
    : null
))
const actionsLocked = computed(
  () => Boolean(record.value?.actions_locked)
    || isActive(record.value?.status),
)
const canWrite = computed(() => hasProjectPermission(project.value, 'project.write'))

function isActive(status?: DeliveryRecordStatus) {
  return status === 'Pending' || status === 'Running'
}

function syncPolling() {
  if (actionsLocked.value && pollingTimer === undefined) {
    pollingTimer = window.setInterval(() => void load(false), 2000)
  } else if (!actionsLocked.value && pollingTimer !== undefined) {
    window.clearInterval(pollingTimer)
    pollingTimer = undefined
  }
}

async function load(showLoading = true) {
  const generation = ++loadGeneration
  const deliveryTargetId = props.deliveryTargetId
  if (showLoading) loading.value = true
  try {
    const nextRecord = await fetchDeliveryRecord(deliveryTargetId)
    if (generation !== loadGeneration) return
    const buildJustStarted = nextRecord.build?.status === 'Running'
      && record.value?.build?.status !== 'Running'
    const deploymentJustStarted = nextRecord.deployment?.status === 'Running'
      && record.value?.deployment?.status !== 'Running'
    record.value = nextRecord
    if (project.value?.id !== nextRecord.project_id) {
      const nextProject = await fetchProject(nextRecord.project_id)
      if (generation !== loadGeneration) return
      project.value = nextProject
    }
    const activePipelines = [
      buildJustStarted ? 'build' : '',
      deploymentJustStarted ? 'deployment' : '',
    ].filter(Boolean)
    expanded.value = [...new Set([...expanded.value, ...activePipelines])]
    syncPolling()
  } finally {
    if (generation === loadGeneration) {
      if (showLoading) loading.value = false
      loaded.value = true
    }
  }
}

async function loadMachines() {
  try {
    machines.value = await fetchAgents()
  } catch {
    machines.value = []
  }
}

async function refresh() {
  await Promise.all([load(), loadMachines()])
}

function goBack() {
  if (!record.value) {
    router.push({ name: 'projects' })
    return
  }
  router.push({
    name: 'service-delivery',
    params: {
      projectId: record.value.project_id,
      serviceId: record.value.service_id,
    },
  })
}

function formatDuration(seconds?: number | null) {
  if (seconds === null || seconds === undefined) return '—'
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const remaining = seconds % 60
  if (hours) return `${hours}h ${minutes}m ${remaining}s`
  if (minutes) return `${minutes}m ${remaining}s`
  return `${remaining}s`
}

function formatPipelineDuration(item?: {
  started_at?: string | null
  finished_at?: string | null
} | null) {
  if (!item?.started_at || !item.finished_at) return '—'
  const seconds = Math.max(
    0,
    Math.round((new Date(item.finished_at).getTime() - new Date(item.started_at).getTime()) / 1000),
  )
  return formatDuration(seconds)
}

function workflowNodeOutput(step: WorkflowNodeRun) {
  return [
    workflow.nodeLog(step),
    step.error_message,
    Object.keys(step.output).length ? JSON.stringify(step.output, null, 2) : '',
  ].filter(Boolean).join('\n\n')
}

function statusIcon(status: string) {
  if (status === 'Ready' || status === 'Succeeded') return CheckCircle2
  if (status === 'Error' || status === 'Failed') return CircleAlert
  if (status === 'Running') return LoaderCircle
  return Clock3
}

function statusClass(status: string) {
  return `status-${status.toLowerCase()}`
}

function snapshotList(value: unknown) {
  return Array.isArray(value) ? value : []
}

function machineLabel(machineId?: string | null) {
  return machineDisplayName(machineId, machines.value)
}

function buildStatusText() {
  if (!record.value?.build) return 'Pending'
  if (record.value.build_reused) return 'Reused existing image'
  if (record.value.build.status === 'Succeeded') {
    return formatPipelineDuration(record.value.build)
  }
  return record.value.build.status
}

function deploymentStatusText() {
  if (!record.value?.deployment) {
    return record.value?.status === 'Error' ? 'Not started' : 'Pending'
  }
  if (record.value.deployment.status === 'Succeeded') {
    return formatPipelineDuration(record.value.deployment)
  }
  return record.value.deployment.status
}

function openRedeploy() {
  if (!record.value || !canWrite.value || actionsLocked.value) return
  redeployOpen.value = true
}

async function removeRecord() {
  if (!record.value || !canWrite.value || actionsLocked.value || actionBusy.value) return
  const accepted = await confirm({
    title: 'Delete deployment record?',
    description: 'This removes the deployment history and execution details. It will not stop or delete the running container.',
    confirmText: 'Delete',
    cancelText: 'Cancel',
    tone: 'danger',
  })
  if (!accepted || !record.value) return
  actionBusy.value = true
  try {
    await deleteDeliveryRecord(record.value.id)
    notify.success('Deployment record deleted')
    goBack()
  } catch (error) {
    notify.error(getErrorMessage(error, 'Failed to delete deployment record'))
  } finally {
    actionBusy.value = false
  }
}

watch(() => props.deliveryTargetId, () => {
  loadGeneration += 1
  if (pollingTimer !== undefined) {
    window.clearInterval(pollingTimer)
    pollingTimer = undefined
  }
  record.value = null
  project.value = null
  machines.value = []
  loaded.value = false
  void refresh()
})
onMounted(() => void refresh())
onBeforeUnmount(() => {
  if (pollingTimer !== undefined) window.clearInterval(pollingTimer)
})
</script>

<template>
  <main class="delivery-detail-page">
    <div class="page-toolbar">
      <ElButton text @click="goBack">
        <ArrowLeft :size="17" />
        Back to deployments
      </ElButton>
      <ElButton :loading="loading" @click="refresh">
        <RefreshCw :size="15" />
        Refresh
      </ElButton>
    </div>

    <div v-if="initialLoading" class="delivery-detail-skeleton" aria-busy="true" aria-label="Loading deployment details">
      <section class="details-card" aria-hidden="true">
        <header class="details-card__header"><UiSkeleton width="190px" height="24px" /><UiSkeleton variant="circle" width="38px" height="38px" /></header>
        <div class="summary-grid">
          <div v-for="item in 4" :key="item" class="summary-item"><UiSkeleton width="72px" /><UiSkeleton :width="item % 2 ? '68%' : '54%'" height="24px" /></div>
          <div v-for="item in 2" :key="`wide-${item}`" class="summary-item summary-item--wide"><UiSkeleton width="64px" /><UiSkeleton :width="item === 1 ? '76%' : '62%'" height="22px" /><UiSkeleton width="48%" /></div>
        </div>
        <div class="delivery-detail-skeleton__settings"><UiSkeleton variant="circle" width="20px" height="20px" /><UiSkeleton width="94px" /><UiSkeleton width="220px" /></div>
      </section>
      <section class="pipeline-card" aria-hidden="true">
        <div v-for="pipeline in 2" :key="pipeline" class="delivery-detail-skeleton__pipeline">
          <UiSkeleton variant="circle" width="20px" height="20px" />
          <UiSkeleton :width="pipeline === 1 ? '72px' : '104px'" />
          <UiSkeleton width="68px" />
          <UiSkeleton variant="rect" width="104px" height="26px" />
        </div>
      </section>
    </div>

    <template v-else-if="record">
      <section class="details-card">
        <header class="details-card__header">
          <h1>Deployment Details</h1>
          <UiMenu v-if="canWrite" trigger-label="Deployment actions">
            <template #trigger>
              <button
                class="details-actions-menu"
                type="button"
                aria-label="Deployment actions"
                :disabled="actionBusy"
              >
                <MoreHorizontal :size="19" />
              </button>
            </template>
            <UiMenuItem
              :disabled="actionsLocked || actionBusy"
              @select="openRedeploy"
            >
              <RefreshCcw :size="16" />
              Redeploy
            </UiMenuItem>
            <UiMenuItem
              danger
              :disabled="actionsLocked || actionBusy"
              @select="removeRecord"
            >
              <Trash2 :size="16" />
              Delete
            </UiMenuItem>
          </UiMenu>
        </header>

        <div class="summary-grid">
          <div class="summary-item">
            <span class="summary-label">Created</span>
            <div v-if="record.source.type === 'git'" class="created-user">
              <span class="avatar-stack">
                <span class="avatar-fallback">
                  {{ (githubUser?.login || '?').slice(0, 2).toUpperCase() }}
                </span>
                <img
                  v-if="githubUser?.avatar_url"
                  :src="githubUser.avatar_url"
                  :alt="`${githubUser.login || 'GitHub user'} avatar`"
                  @error="($event.currentTarget as HTMLImageElement).remove()"
                >
              </span>
              <div>
                <strong>{{ githubUser?.login || 'GitHub' }}</strong>
                <span>{{ formatDateTime(record.pushed_at) }}</span>
              </div>
            </div>
            <strong v-else class="summary-value">{{ formatDateTime(record.pushed_at) }}</strong>
          </div>
          <div class="summary-item">
            <span class="summary-label">Status</span>
            <span class="inline-status" :class="statusClass(record.status)">
              <span class="status-dot" />
              {{ record.status }}
            </span>
          </div>
          <div class="summary-item">
            <span class="summary-label">Duration</span>
            <strong class="summary-value"><Clock3 :size="17" />{{ formatDuration(record.duration_seconds) }}</strong>
          </div>
          <div class="summary-item">
            <span class="summary-label">Environment</span>
            <UiEnvironmentBadge :name="record.environment" />
          </div>
          <div class="summary-item summary-item--wide">
            <span class="summary-label">Image</span>
            <div class="image-summary">
              <Box :size="17" />
              <div>
                <strong class="font-mono">
                  {{ record.image_repository && record.image_tag
                    ? `${record.image_repository}:${record.image_tag}`
                    : imageAddress(record.build?.resolved_image, record.build?.image_tag) }}
                </strong>
                <span v-if="record.image_tag">
                  tag: <span class="font-mono">{{ record.image_tag }}</span>
                  <template v-if="record.source.type === 'image'"> · digest {{ record.image_digest.slice(0, 19) }}…</template>
                  <template v-else-if="record.build">
                  <template v-if="record.build.build_number"> · build #{{ record.build.build_number }}</template>
                  <template v-if="record.build.build_platforms.length"> · {{ record.build.build_platforms.join(', ') }}</template>
                  </template>
                </span>
              </div>
            </div>
          </div>
          <div
            v-if="record.source.type !== 'image'"
            class="summary-item summary-item--wide"
          >
            <span class="summary-label">Source</span>
            <div v-if="record.source.type === 'git'" class="source-lines">
              <span>
                <a
                  v-if="record.source.reference_type === 'branch' && githubBranchUrl(githubRepositoryFullName, record.source.branch || '')"
                  class="git-meta git-link font-mono"
                  :href="githubBranchUrl(githubRepositoryFullName, record.source.branch || '')"
                  target="_blank"
                  rel="noopener noreferrer"
                  :title="`View branch ${record.source.branch} on GitHub`"
                  @click.stop
                  @keydown.stop
                >
                  <span class="git-meta__icon" aria-hidden="true"><GitBranch :size="16" /></span>
                  {{ record.source.branch }}
                </a>
                <span v-else class="git-meta font-mono">
                  <span class="git-meta__icon" aria-hidden="true"><GitBranch :size="16" /></span>
                  {{ record.source.reference_type === 'commit' ? 'Detached commit' : record.source.branch }}
                </span>
              </span>
              <span>
                <a
                  v-if="githubCommitUrl(githubRepositoryFullName, record.source.commit_sha)"
                  class="git-meta git-link font-mono"
                  :href="githubCommitUrl(githubRepositoryFullName, record.source.commit_sha)"
                  target="_blank"
                  rel="noopener noreferrer"
                  :title="`View commit ${record.source.commit_sha} on GitHub`"
                  @click.stop
                  @keydown.stop
                >
                  <span class="git-meta__icon" aria-hidden="true"><GitCommitHorizontal :size="16" /></span>
                  {{ shortCommitSha(record.source.commit_sha) }}
                </a>
                <span v-else class="git-meta font-mono">
                  <span class="git-meta__icon" aria-hidden="true"><GitCommitHorizontal :size="16" /></span>
                  {{ shortCommitSha(record.source.commit_sha) }}
                </span>
                <span>{{ record.source.message }}</span>
              </span>
            </div>
          </div>
        </div>

        <ElCollapse v-model="expanded" class="detail-collapse">
          <ElCollapseItem name="settings">
            <template #title>
              <div class="collapse-title">
                <Settings2 :size="18" />
                <span>Settings</span>
                <small>Snapshot v{{ record.snapshot.snapshot_version }} · {{ formatDateTime(record.snapshot.captured_at) }}</small>
              </div>
            </template>
            <div class="snapshot-content">
              <section class="snapshot-section">
                <h3>Build and service</h3>
                <dl>
                  <div><dt>Service</dt><dd>{{ serviceSnapshot.name || '—' }}</dd></div>
                  <div><dt>Repository</dt><dd class="font-mono">{{ serviceSnapshot.image_repository || '—' }}</dd></div>
                  <div>
                    <dt>Build Machine</dt>
                    <dd :title="buildSnapshot.agent_id || undefined">
                      {{ machineLabel(buildSnapshot.agent_id) }}
                    </dd>
                  </div>
                  <template v-if="record.source.type === 'git'">
                    <div>
                      <dt>GitHub repository</dt>
                      <dd v-if="githubRepositoryFullName">
                        <a
                          class="git-link font-mono"
                          :href="githubRepositoryUrl(githubRepositoryFullName)"
                          target="_blank"
                          rel="noopener noreferrer"
                          :title="`View repository ${githubRepositoryFullName} on GitHub`"
                        >
                          {{ buildSnapshot.github_repository_full_name }}
                        </a>
                      </dd>
                      <dd v-else>—</dd>
                    </div>
                    <div><dt>Dockerfile</dt><dd class="font-mono">{{ buildSnapshot.dockerfile_path || 'Dockerfile' }}</dd></div>
                    <div><dt>Build context</dt><dd class="font-mono">{{ buildSnapshot.context_dir || '.' }}</dd></div>
                    <div><dt>Build platforms</dt><dd>{{ snapshotList(buildSnapshot.platforms).join(', ') || 'default' }}</dd></div>
                    <div><dt>Build timeout</dt><dd>{{ buildSnapshot.timeout_minutes || 10 }} minutes</dd></div>
                  </template>
                </dl>
              </section>

              <section class="snapshot-section">
                <h3>Runtime</h3>
                <dl>
                  <div>
                    <dt>Running Machine</dt>
                    <dd :title="environmentSnapshot.agent_id || undefined">
                      {{ machineLabel(environmentSnapshot.agent_id) }}
                    </dd>
                  </div>
                  <div><dt>Container</dt><dd class="font-mono">{{ environmentSnapshot.container_name || '—' }}</dd></div>
                  <div><dt>Restart policy</dt><dd>{{ environmentSnapshot.restart_policy || '—' }}</dd></div>
                  <div><dt>Memory</dt><dd>{{ environmentSnapshot.memory_limit_mb }} MB</dd></div>
                  <div><dt>CPU</dt><dd>{{ environmentSnapshot.cpu_limit }}</dd></div>
                  <div><dt>Health check</dt><dd>{{ healthSnapshot.port ? `:${healthSnapshot.port}${healthSnapshot.path}` : 'Disabled' }}</dd></div>
                </dl>
              </section>

              <section class="snapshot-section snapshot-section--wide">
                <h3>Ports, networks and volumes</h3>
                <div class="snapshot-chips">
                  <span
                    v-for="port in snapshotList(environmentSnapshot.ports)"
                    :key="`${port.host_port}-${port.container_port}`"
                    class="snapshot-chip font-mono"
                  >
                    {{ port.host_port }}:{{ port.container_port }}
                  </span>
                  <span
                    v-for="network in snapshotList(environmentSnapshot.networks)"
                    :key="network.id"
                    class="snapshot-chip font-mono"
                  >
                    {{ network.docker_name }}
                  </span>
                  <span
                    v-for="volume in snapshotList(environmentSnapshot.volumes)"
                    :key="volume"
                    class="snapshot-chip font-mono"
                  >
                    {{ volume }}
                  </span>
                  <span
                    v-if="!snapshotList(environmentSnapshot.ports).length
                      && !snapshotList(environmentSnapshot.networks).length
                      && !snapshotList(environmentSnapshot.volumes).length"
                    class="muted"
                  >
                    No mappings configured
                  </span>
                </div>
              </section>

              <section class="snapshot-section snapshot-section--wide">
                <h3>Environment variables</h3>
                <div v-if="snapshotList(environmentSnapshot.env).length" class="env-table">
                  <div v-for="variable in snapshotList(environmentSnapshot.env)" :key="variable.key">
                    <code>{{ variable.key }}</code>
                    <span class="font-mono">{{ variable.value }}</span>
                    <small v-if="variable.sensitive">Sensitive</small>
                  </div>
                </div>
                <span v-else class="muted">No environment variables configured</span>
              </section>
            </div>
          </ElCollapseItem>
        </ElCollapse>
      </section>

      <section class="pipeline-card">
        <ElCollapse v-model="expanded" class="pipeline-collapse">
          <ElCollapseItem v-if="record.source.type === 'git'" name="build">
            <template #title>
              <div class="pipeline-title">
                <Box :size="19" />
                <strong>Build</strong>
                <span v-if="record.build && !record.build_reused">{{ buildWorkflowNodes.length }} nodes</span>
                <span
                  class="pipeline-title__status"
                  :class="statusClass(record.build_reused ? 'Succeeded' : (record.build?.status || 'Pending'))"
                >
                  <component
                    :is="statusIcon(record.build_reused ? 'Succeeded' : (record.build?.status || 'Pending'))"
                    :size="17"
                    :class="{ spinning: record.build?.status === 'Running' && !record.build_reused }"
                  />
                  {{ buildStatusText() }}
                </span>
              </div>
            </template>
            <div v-if="record.build" class="pipeline-body">
              <div class="pipeline-metadata pipeline-metadata--build">
                <span>
                  <strong>Image</strong>
                  <span class="image-reference">
                    <code>{{ imageAddress(record.build.resolved_image, record.build.image_tag) }}</code>
                    <small>tag: <code>{{ record.build.image_tag }}</code></small>
                  </span>
                </span>
                <span>
                  <strong>Build Machine</strong>
                  <span :title="record.build.agent_id">
                    {{ machineLabel(record.build.agent_id) }}
                  </span>
                </span>
              </div>
              <div v-if="record.build_reused" class="reused-build-note">
                <CheckCircle2 :size="17" />
                This deployment reused the existing image, so no new build steps were run.
              </div>
              <WorkflowStepList
                v-else
                :steps="buildWorkflowNodes"
                :output="workflowNodeOutput"
                empty-text="No log output for this step."
              />
            </div>
            <div v-else class="pipeline-empty">{{ record.build_waiting_reason }}</div>
          </ElCollapseItem>

          <ElCollapseItem name="deployment">
            <template #title>
              <div class="pipeline-title">
                <Server :size="19" />
                <strong>Deployment</strong>
                <span v-if="record.deployment">{{ deploymentWorkflowNodes.length }} nodes</span>
                <span class="pipeline-title__status" :class="statusClass(record.deployment?.status || 'Pending')">
                  <component
                    :is="statusIcon(record.deployment?.status || 'Pending')"
                    :size="17"
                    :class="{ spinning: record.deployment?.status === 'Running' }"
                  />
                  {{ deploymentStatusText() }}
                </span>
              </div>
            </template>
            <div v-if="record.deployment" class="pipeline-body">
              <div class="pipeline-metadata">
                <span>
                  <strong>Running Machine</strong>
                  <span :title="record.deployment.target_agent_id">
                    {{ machineLabel(record.deployment.target_agent_id) }}
                  </span>
                </span>
                <span><strong>Container</strong><code>{{ record.deployment.container_name }}</code></span>
                <span><strong>Environment</strong><span>{{ record.deployment.environment_name }}</span></span>
                <span>
                  <strong>Image</strong>
                  <span class="image-reference">
                    <code>{{ imageAddress(record.deployment.resolved_image, record.deployment.image_tag) }}</code>
                    <small>tag: <code>{{ record.deployment.image_tag }}</code></small>
                  </span>
                </span>
              </div>
              <WorkflowStepList
                :steps="deploymentWorkflowNodes"
                :output="workflowNodeOutput"
                empty-text="No execution details for this step."
              />
            </div>
            <div v-else class="pipeline-empty">{{ record.deployment_waiting_reason }}</div>
          </ElCollapseItem>
        </ElCollapse>
      </section>
    </template>

    <section v-else class="not-found-card">
      Deployment record was not found.
    </section>

    <DeliveryRedeployModal
      v-if="canWrite"
      :open="redeployOpen"
      :record="record"
      @update:open="redeployOpen = $event"
    />
  </main>
</template>

<style scoped>
.delivery-detail-page {
  min-height: 100%;
  padding: 22px;
  box-sizing: border-box;
  background: #f7f7f8;
  color: #27272a;
}

.page-toolbar {
  max-width: 1440px;
  display: flex;
  justify-content: space-between;
  margin: 0 auto 12px;
}

.details-card,
.pipeline-card,
.not-found-card {
  max-width: 1440px;
  margin: 0 auto 16px;
  overflow: hidden;
  border: 1px solid #e4e4e7;
  border-radius: 12px;
  background: #fff;
  box-shadow: 0 1px 2px rgb(0 0 0 / 2%);
}

.details-card__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 22px;
  border-bottom: 1px solid #ececef;
}
.delivery-detail-skeleton__settings,
.delivery-detail-skeleton__pipeline { display: flex; align-items: center; gap: 12px; padding: 18px 22px; border-top: 1px solid #ececef; }
.delivery-detail-skeleton__pipeline { min-height: 58px; box-sizing: border-box; }
.delivery-detail-skeleton__pipeline > :last-child { margin-left: auto; }

h1 {
  max-width: 900px;
  margin: 0;
  font-size: 18px;
  line-height: 1.35;
}

.details-actions-menu {
  width: 38px;
  height: 38px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 0;
  border-radius: 8px;
  background: #f4f4f5;
  color: #27272a;
  cursor: pointer;
}

.details-actions-menu:hover:not(:disabled),
.details-actions-menu[data-state='open'] {
  background: #e4e4e7;
}

.details-actions-menu:focus-visible {
  outline: 2px solid #2563eb;
  outline-offset: 2px;
}

.details-actions-menu:disabled {
  cursor: not-allowed;
  opacity: .55;
}

.inline-status,
.pipeline-title__status {
  display: inline-flex;
  align-items: center;
  gap: 7px;
}

.status-ready,
.status-succeeded { color: #0f766e; }
.status-error,
.status-failed { color: #e11d48; }
.status-running { color: #2563eb; }
.status-pending { color: #b45309; }
.status-canceled,
.status-skipped { color: #71717a; }

.summary-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 22px 28px;
  padding: 22px;
}

.summary-item {
  min-width: 0;
  display: flex;
  align-items: flex-start;
  flex-direction: column;
  gap: 9px;
}

.summary-item--wide {
  grid-column: span 2;
}

.summary-label {
  color: #71717a;
  font-size: 12px;
  font-weight: 500;
}

.summary-value {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
}

.created-user,
.image-summary,
.source-lines > span {
  display: flex;
  align-items: center;
}

.created-user {
  gap: 9px;
}

.avatar-stack,
.created-user img,
.avatar-fallback {
  width: 30px;
  height: 30px;
  border: 1px solid #e4e4e7;
  border-radius: 999px;
}

.created-user img {
  position: absolute;
  inset: 0;
  object-fit: cover;
}

.avatar-stack {
  position: relative;
  overflow: hidden;
}

.avatar-fallback {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: #f4f4f5;
  font-size: 10px;
  font-weight: 700;
}

.created-user div {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 12px;
}

.created-user strong {
  font-size: 13px;
}

.created-user span {
  color: #71717a;
}

.inline-status {
  font-size: 14px;
  font-weight: 600;
}

.status-dot {
  width: 9px;
  height: 9px;
  border-radius: 999px;
  background: currentColor;
}

.image-summary {
  min-width: 0;
  gap: 10px;
}

.image-summary > svg {
  flex: 0 0 auto;
  color: #71717a;
}

.image-summary div,
.source-lines {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.image-summary strong {
  max-width: 100%;
  overflow: hidden;
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.image-summary span,
.source-lines span {
  color: #71717a;
  font-size: 12px;
}

.source-lines > span {
  min-width: 0;
  gap: 8px;
}

.source-lines .font-mono {
  color: #3f3f46;
}

.git-meta {
  min-width: 0;
  width: fit-content;
  max-width: 100%;
  justify-self: start;
  gap: 7px;
  color: #52525b;
  font-size: 13px;
  overflow: hidden;
  white-space: nowrap;
}

.git-meta__icon {
  width: 15px;
  height: 15px;
  display: inline-flex;
  flex: 0 0 15px;
  align-items: center;
  justify-content: center;
}

.git-meta__icon svg {
  width: 15px;
  height: 15px;
  flex: 0 0 auto;
}

.git-link {
  border-radius: 5px;
  text-decoration: none;
  transition: color .16s ease, background .16s ease;
}

.git-link:hover {
  color: #2563eb;
  text-decoration: underline;
  text-underline-offset: 3px;
}

.git-link:focus-visible {
  outline: 2px solid #2563eb;
  outline-offset: 3px;
}

.font-mono,
code,
pre {
  font-family: "Geist Mono", monospace;
}

.detail-collapse {
  border-top: 1px solid #ececef;
  border-bottom: 0;
}

.detail-collapse :deep(.el-collapse-item__header),
.pipeline-collapse :deep(.el-collapse-item__header) {
  min-height: 62px;
  height: auto;
  padding: 0 22px;
  border-bottom-color: #ececef;
}

.detail-collapse :deep(.el-collapse-item__content),
.pipeline-collapse :deep(.el-collapse-item__content) {
  padding: 0;
}

.collapse-title,
.pipeline-title {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 10px;
}

.collapse-title small {
  margin-left: 4px;
  color: #a1a1aa;
  font-weight: 400;
}

.snapshot-content {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
  padding: 20px 22px 24px;
  background: #fafafa;
}

.snapshot-section {
  padding: 18px;
  border: 1px solid #e4e4e7;
  border-radius: 10px;
  background: #fff;
}

.snapshot-section--wide {
  grid-column: 1 / -1;
}

.snapshot-section h3 {
  margin: 0 0 14px;
  font-size: 14px;
}

.snapshot-section dl {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 13px 20px;
  margin: 0;
}

.snapshot-section dl div {
  min-width: 0;
}

.snapshot-section dt {
  margin-bottom: 3px;
  color: #71717a;
  font-size: 11px;
}

.snapshot-section dd {
  margin: 0;
  overflow-wrap: anywhere;
  font-size: 12px;
}

.snapshot-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
}

.snapshot-chip {
  padding: 5px 8px;
  border: 1px solid #e4e4e7;
  border-radius: 6px;
  background: #fafafa;
  font-size: 11px;
}

.env-table {
  display: grid;
  border: 1px solid #e4e4e7;
  border-radius: 8px;
}

.env-table > div {
  display: grid;
  grid-template-columns: minmax(150px, .7fr) minmax(200px, 1fr) 80px;
  gap: 12px;
  padding: 9px 11px;
  border-bottom: 1px solid #ececef;
  font-size: 11px;
}

.env-table > div:last-child {
  border-bottom: 0;
}

.env-table small {
  color: #71717a;
}

.muted {
  color: #a1a1aa;
  font-size: 12px;
}

.pipeline-collapse {
  border: 0;
}

.pipeline-title strong {
  font-size: 14px;
}

.pipeline-title > span:not(.pipeline-title__status) {
  color: #a1a1aa;
  font-size: 12px;
}

.pipeline-title__status {
  margin-left: auto;
  padding-right: 14px;
  font-size: 12px;
  font-weight: 600;
}

.pipeline-body {
  padding: 18px 22px 24px;
  background: #fafafa;
}

.pipeline-metadata {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.pipeline-metadata--build {
  grid-template-columns: minmax(0, 2fr) minmax(180px, 1fr);
}

.pipeline-metadata > span {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
}

.pipeline-metadata strong {
  color: #71717a;
  font-size: 11px;
  font-weight: 500;
}

.pipeline-metadata code {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.image-reference {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.image-reference small {
  color: #71717a;
  font-size: 11px;
}

.reused-build-note {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 13px;
  border: 1px solid #99f6e4;
  border-radius: 9px;
  background: #f0fdfa;
  color: #0f766e;
  font-size: 12px;
}

.pipeline-empty {
  color: #71717a;
  font-size: 12px;
}

.pipeline-empty {
  padding: 24px;
  background: #fafafa;
}

.not-found-card {
  min-height: 260px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #71717a;
}

.redeploy-form {
  display: grid;
  gap: 22px;
}

.redeploy-section,
.redeploy-strategies {
  display: grid;
  gap: 12px;
}

.redeploy-label,
.redeploy-strategies legend {
  padding: 0;
  color: #52525b;
  font-size: 13px;
  font-weight: 600;
}

.redeploy-strategies legend {
  margin-bottom: 8px;
}

.redeploy-environment {
  min-height: 52px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 14px;
  border: 1px solid #e4e4e7;
  border-radius: 9px;
}

.redeploy-environment > span {
  color: #71717a;
  font-size: 12px;
}

.redeploy-source {
  display: grid;
  gap: 10px;
  padding: 16px;
  border: 1px solid #e4e4e7;
  border-radius: 10px;
  color: #52525b;
}

.redeploy-source > div {
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 9px;
  font-size: 13px;
}

.redeploy-source__title {
  color: #27272a;
}

.redeploy-source__title > strong {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.redeploy-source__title > span:last-child {
  margin-left: auto;
  padding: 3px 8px;
  border-radius: 999px;
  background: #dbeafe;
  color: #2563eb;
  font-size: 11px;
}

.source-radio {
  width: 13px;
  height: 13px;
  flex: 0 0 auto;
  box-sizing: border-box;
  border: 4px solid #27272a;
  border-radius: 999px;
}

.redeploy-source code,
.redeploy-source > div > span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.redeploy-strategies {
  margin: 0;
  padding: 0;
  border: 0;
}

.strategy-card {
  display: flex;
  align-items: flex-start;
  gap: 11px;
  padding: 14px;
  border: 1px solid #e4e4e7;
  border-radius: 9px;
  cursor: pointer;
}

.strategy-card--selected {
  border-color: #27272a;
  box-shadow: 0 0 0 1px #27272a;
}

.strategy-card--disabled {
  background: #fafafa;
  cursor: not-allowed;
  opacity: .6;
}

.strategy-card input {
  margin: 2px 0 0;
}

.strategy-card > span {
  display: grid;
  gap: 4px;
}

.strategy-card strong {
  font-size: 13px;
}

.strategy-card small {
  color: #71717a;
  font-size: 12px;
  line-height: 1.5;
}

.redeploy-footer {
  width: 100%;
  display: flex;
  justify-content: space-between;
  gap: 8px;
}

.spinning {
  animation: spin 1.2s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

@media (max-width: 900px) {
  .summary-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .pipeline-metadata {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .delivery-detail-page {
    padding: 12px;
  }

  .details-card__header,
  .summary-grid {
    padding: 17px;
  }

  .summary-grid,
  .snapshot-content,
  .snapshot-section dl {
    grid-template-columns: 1fr;
  }

  .summary-item--wide,
  .snapshot-section--wide {
    grid-column: auto;
  }

  .pipeline-metadata {
    grid-template-columns: 1fr;
  }

  .env-table > div {
    grid-template-columns: 1fr;
  }
}
</style>
