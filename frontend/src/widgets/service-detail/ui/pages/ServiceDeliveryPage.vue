<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import {
  ElDatePicker,
  ElOption,
  ElPagination,
  ElSelect,
} from 'element-plus'
import {
  GitBranch,
  GitCommitHorizontal,
  Box,
  MoreHorizontal,
  Plus,
  RefreshCcw,
  RotateCcw,
  Search,
  Settings,
  Tag,
} from 'lucide-vue-next'
import {
  fetchDeliveryRecord,
  fetchDeliveryRecords,
  type DeliveryRecord,
  type DeliveryRecordFacets,
  type DeliveryRecordStatus,
} from '@/entities/delivery'
import DeliveryRedeployModal from '@/features/delivery-actions/ui/DeliveryRedeployModal.vue'
import DeliveryRollbackModal from '@/features/delivery-actions/ui/DeliveryRollbackModal.vue'
import type { ContainerStatus } from '@/entities/service'
import { getErrorMessage } from '@/shared/lib/errors'
import {
  githubBranchUrl,
  githubCommitUrl,
  shortCommitSha,
} from '@/shared/lib/githubLinks'
import { formatDateTime } from '@/shared/lib/time'
import { notify } from '@/shared/lib/uiFeedback'
import {
  UiEnvironmentBadge,
  UiMenu,
  UiMenuItem,
  UiMenuSeparator,
  UiMultiSelect,
  UiSkeleton,
  type UiMultiSelectOption,
} from '@/shared/ui'
import { currentDeliveryRecordIds } from '../../model/currentDeliveryRecords'
import DeliveryAuthorPopover from './DeliveryAuthorPopover.vue'

const props = withDefaults(defineProps<{
  projectId: string
  serviceId: string
  githubRepositoryFullName: string
  environmentStatuses: Record<string, ContainerStatus | null>
  readOnly?: boolean
}>(), { readOnly: false })
const emit = defineEmits<{
  'create-deployment': []
}>()
const router = useRouter()
const PAGE_SIZE = 10
const ALL_BRANCHES_OPTION = '__all_branches__'
const ALL_ENVIRONMENTS_OPTION = '__all_environments__'
const STATUS_COLORS: Record<DeliveryRecordStatus, string> = {
  Ready: '#2dd4bf',
  Error: '#f43f5e',
  Running: '#3b82f6',
  Pending: '#f59e0b',
  Canceled: '#a1a1aa',
}

const records = ref<DeliveryRecord[]>([])
const facets = ref<DeliveryRecordFacets>({
  branches: [],
  environments: [],
  statuses: ['Ready', 'Error', 'Running', 'Pending', 'Canceled'],
})
const page = ref(1)
const total = ref(0)
const loading = ref(false)
const loaded = ref(false)
const initialLoading = computed(() => !loaded.value)
const selectedBranch = ref(ALL_BRANCHES_OPTION)
const selectedEnvironment = ref(ALL_ENVIRONMENTS_OPTION)
const selectedStatuses = ref<DeliveryRecordStatus[]>([
  'Ready',
  'Error',
  'Running',
  'Pending',
])
const dateRange = ref<[Date, Date] | null>(null)
const rollbackOpen = ref(false)
const rollbackTarget = ref<DeliveryRecord | null>(null)
const redeployOpen = ref(false)
const redeployRecord = ref<import('@/entities/delivery').DeliveryRecordDetail | null>(null)
const actionLoadingId = ref('')
let pollingTimer: number | undefined
let loadInFlight = false
let reloadPending = false

const hasActiveRecords = computed(() => records.value.some(
  record => record.status === 'Pending' || record.status === 'Running',
))
const statusOptions = computed<UiMultiSelectOption[]>(() =>
  facets.value.statuses.map(status => ({
    label: status,
    value: status,
    color: STATUS_COLORS[status],
  })),
)
const currentRecordIds = computed(() =>
  currentDeliveryRecordIds(records.value, props.environmentStatuses),
)

function formatDuration(seconds?: number | null) {
  if (seconds === null || seconds === undefined) return '—'
  const minutes = Math.floor(seconds / 60)
  const remaining = seconds % 60
  return minutes ? `${minutes}m ${remaining}s` : `${remaining}s`
}

function statusClass(status: DeliveryRecordStatus) {
  return `status-${status.toLowerCase()}`
}

function rangeBoundary(date: Date, end: boolean) {
  const value = new Date(date)
  value.setHours(end ? 23 : 0, end ? 59 : 0, end ? 59 : 0, end ? 999 : 0)
  return value.toISOString()
}

function syncPolling() {
  if (hasActiveRecords.value && pollingTimer === undefined) {
    pollingTimer = window.setInterval(() => void load(false), 5000)
  } else if (!hasActiveRecords.value && pollingTimer !== undefined) {
    window.clearInterval(pollingTimer)
    pollingTimer = undefined
  }
}

async function load(showLoading = true) {
  if (loadInFlight) {
    if (showLoading) reloadPending = true
    return
  }
  loadInFlight = true
  const projectId = props.projectId
  const serviceId = props.serviceId
  if (showLoading) loading.value = true
  try {
    const result = await fetchDeliveryRecords(projectId, serviceId, {
      page: page.value,
      pageSize: PAGE_SIZE,
      branches: selectedBranch.value === ALL_BRANCHES_OPTION
        ? []
        : [selectedBranch.value],
      environments: selectedEnvironment.value === ALL_ENVIRONMENTS_OPTION
        ? []
        : [selectedEnvironment.value],
      statuses: selectedStatuses.value,
      pushedFrom: dateRange.value ? rangeBoundary(dateRange.value[0], false) : undefined,
      pushedTo: dateRange.value ? rangeBoundary(dateRange.value[1], true) : undefined,
    })
    if (projectId !== props.projectId || serviceId !== props.serviceId) return
    records.value = result.items
    total.value = result.total
    facets.value = {
      ...result.facets,
      branches: result.facets.branches
        .map(branch => branch.trim())
        .filter(Boolean),
    }
    syncPolling()
  } finally {
    loadInFlight = false
    if (showLoading) loading.value = false
    if (projectId === props.projectId && serviceId === props.serviceId) loaded.value = true
    if (reloadPending) {
      reloadPending = false
      void load()
    }
  }
}

function resetAndLoad() {
  page.value = 1
  void load()
}

function resetResourceAndLoad() {
  records.value = []
  total.value = 0
  loaded.value = false
  page.value = 1
  void load()
}

function openRecord(record: DeliveryRecord) {
  router.push({
    name: 'delivery-detail',
    params: { deliveryTargetId: record.id },
  })
}

function sourceActionLabel(record: DeliveryRecord) {
  const sourceId = record.source_delivery_target_id
  const shortId = sourceId ? sourceId.slice(0, 8) : ''
  return record.trigger_type === 'redeploy'
    ? `Redeploy of${shortId ? ` ${shortId}` : ''}`
    : `Rollback to${shortId ? ` ${shortId}` : ''}`
}

function recordTitle(record: DeliveryRecord) {
  if (record.source.type === 'image') {
    return `Deploy ${record.source.short_repository}:${record.source.tag}`
  }
  return record.source.message || `Commit ${record.source.commit_sha.slice(0, 7)}`
}

function rollbackDisabledReason(record: DeliveryRecord) {
  if (currentRecordIds.value.has(record.id)) {
    return `This Deployment Is Already In ${record.environment}`
  }
  if (record.status !== 'Ready') {
    return 'Only Ready deployments can be rolled back'
  }
  return ''
}

function openRollback(record: DeliveryRecord) {
  if (rollbackDisabledReason(record)) return
  rollbackTarget.value = record
  rollbackOpen.value = true
}

async function openRedeploy(record: DeliveryRecord) {
  if (
    actionLoadingId.value
    || record.status === 'Pending'
    || record.status === 'Running'
  ) return
  actionLoadingId.value = record.id
  try {
    redeployRecord.value = await fetchDeliveryRecord(record.id)
    redeployOpen.value = true
  } catch (error) {
    notify.error(getErrorMessage(error, 'Failed to load deployment'))
  } finally {
    actionLoadingId.value = ''
  }
}

function openSettings() {
  router.push({
    name: 'service-settings',
    params: { projectId: props.projectId, serviceId: props.serviceId },
    query: { tab: 'build-and-deployment' },
  })
}

watch(
  [selectedBranch, selectedEnvironment, selectedStatuses, dateRange],
  resetAndLoad,
  { deep: true },
)
watch(() => [props.projectId, props.serviceId], resetResourceAndLoad)
onMounted(() => void load())
onBeforeUnmount(() => {
  if (pollingTimer !== undefined) window.clearInterval(pollingTimer)
})
</script>

<template>
  <section class="delivery-records">
    <div class="delivery-filters">
      <ElSelect
        v-model="selectedBranch"
        aria-label="Filter by branch"
      >
        <ElOption label="All branches" :value="ALL_BRANCHES_OPTION" />
        <ElOption
          v-for="branch in facets.branches"
          :key="branch"
          :label="branch"
          :value="branch"
        />
      </ElSelect>
      <ElSelect
        v-model="selectedEnvironment"
        aria-label="Filter by environment"
      >
        <ElOption label="All Environments" :value="ALL_ENVIRONMENTS_OPTION" />
        <ElOption
          v-for="environment in facets.environments"
          :key="environment"
          :label="environment"
          :value="environment"
        />
      </ElSelect>
      <ElDatePicker
        v-model="dateRange"
        type="daterange"
        range-separator="to"
        start-placeholder="Start date"
        end-placeholder="End date"
        unlink-panels
        aria-label="Filter by push date"
      />
      <UiMultiSelect
        v-model="selectedStatuses"
        :options="statusOptions"
        label="Status"
        aria-label="Filter by status"
      />
      <UiMenu v-if="!readOnly" trigger-label="Deployment actions">
        <UiMenuItem @select="openSettings">
          <Settings :size="16" />
          Settings
        </UiMenuItem>
        <UiMenuItem @select="emit('create-deployment')">
          <Plus :size="16" />
          Create Deployment
        </UiMenuItem>
      </UiMenu>
    </div>

    <div
      class="delivery-list"
      :class="{ 'has-records': records.length || initialLoading }"
      :aria-busy="initialLoading || undefined"
      aria-live="polite"
    >
      <div v-if="initialLoading" class="delivery-list__scroll" aria-hidden="true">
        <div v-for="row in 5" :key="row" class="delivery-row delivery-row--skeleton">
          <UiSkeleton :width="row % 2 ? '76%' : '62%'" />
          <div class="delivery-skeleton-status"><UiSkeleton variant="circle" width="8px" height="8px" /><UiSkeleton width="72px" /></div>
          <UiSkeleton variant="rect" width="104px" height="26px" />
          <div class="delivery-tail delivery-tail--skeleton"><UiSkeleton width="78%" /><UiSkeleton width="68%" /><UiSkeleton width="82%" /></div>
          <UiSkeleton variant="circle" width="28px" height="28px" />
        </div>
      </div>
      <div v-else-if="records.length" class="delivery-list__scroll">
        <div
          v-for="record in records"
          :key="record.id"
          class="delivery-row"
          role="link"
          tabindex="0"
          @click="openRecord(record)"
          @keydown.enter="openRecord(record)"
        >
          <span class="commit-message" :title="recordTitle(record)">
            {{ recordTitle(record) }}
          </span>
          <span class="deployment-status">
            <span class="status-dot" :class="statusClass(record.status)" />
            <strong>{{ record.status }}</strong>
            <span>{{ formatDuration(record.duration_seconds) }}</span>
          </span>
          <UiEnvironmentBadge
            :name="record.environment"
            :current="currentRecordIds.has(record.id)"
          />
          <span class="delivery-tail">
            <template v-if="(record.trigger_type === 'push' || record.trigger_type === 'manual') && record.source.type === 'git'">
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
                <span class="git-meta__icon" aria-hidden="true">
                  <GitBranch :size="15" />
                </span>
                {{ record.source.branch }}
              </a>
              <span v-else class="git-meta font-mono">
                <span class="git-meta__icon" aria-hidden="true">
                  <GitBranch :size="15" />
                </span>
                {{ record.source.reference_type === 'commit' ? 'Detached commit' : record.source.branch }}
              </span>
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
                <span class="git-meta__icon" aria-hidden="true">
                  <GitCommitHorizontal :size="15" />
                </span>
                {{ shortCommitSha(record.source.commit_sha) }}
              </a>
              <span v-else class="git-meta font-mono">
                <span class="git-meta__icon" aria-hidden="true">
                  <GitCommitHorizontal :size="15" />
                </span>
                {{ shortCommitSha(record.source.commit_sha) }}
              </span>
            </template>
            <template v-else-if="record.source.type === 'image' && record.trigger_type === 'manual'">
              <RouterLink
                class="git-meta git-link font-mono"
                :to="{ name: 'image-repository-detail', params: { repositoryId: record.source.repository_id } }"
                :title="record.source.repository"
                @click.stop
                @keydown.stop
              >
                <span class="git-meta__icon" aria-hidden="true"><Box :size="15" /></span>
                {{ record.source.short_repository }}
              </RouterLink>
              <span class="git-meta font-mono" :title="record.source.digest">
                <span class="git-meta__icon" aria-hidden="true"><Tag :size="15" /></span>
                {{ record.source.tag }}
              </span>
            </template>
            <RouterLink
              v-else-if="record.source_delivery_target_id"
              class="git-meta git-link delivery-source-meta"
              :to="{
                name: 'delivery-detail',
                params: { deliveryTargetId: record.source_delivery_target_id },
              }"
              :title="`View source deployment ${record.source_delivery_target_id}`"
              @click.stop
              @keydown.stop
            >
              <span class="git-meta__icon" aria-hidden="true">
                <RefreshCcw v-if="record.trigger_type === 'redeploy'" :size="15" />
                <RotateCcw v-else :size="15" />
              </span>
              {{ sourceActionLabel(record) }}
            </RouterLink>
            <span v-else class="git-meta delivery-source-meta">
              <span class="git-meta__icon" aria-hidden="true">
                <RefreshCcw v-if="record.trigger_type === 'redeploy'" :size="15" />
                <RotateCcw v-else :size="15" />
              </span>
              {{ sourceActionLabel(record) }}
            </span>
            <span class="push-meta">
              <span class="push-time">{{ formatDateTime(record.pushed_at) }}</span>
              <DeliveryAuthorPopover
                v-if="record.source.type === 'git'"
                :metadata="record.source.github_metadata"
              />
            </span>
          </span>
          <span class="row-actions" @click.stop @keydown.stop>
            <UiMenu trigger-label="More deployment actions">
              <template #trigger>
                <button
                  class="row-actions__trigger"
                  type="button"
                  aria-label="More deployment actions"
                  @click.stop
                  @keydown.stop
                >
                  <MoreHorizontal :size="18" />
                </button>
              </template>
              <UiMenuItem
                v-if="!readOnly"
                :disabled="Boolean(rollbackDisabledReason(record))"
                :tooltip="rollbackDisabledReason(record)"
                @select="openRollback(record)"
              >
                <RotateCcw :size="16" />
                Rollback
              </UiMenuItem>
              <UiMenuSeparator v-if="!readOnly" />
              <UiMenuItem @select="openRecord(record)">
                <Search :size="16" />
                Inspect Deployment
              </UiMenuItem>
              <UiMenuItem
                v-if="!readOnly"
                :disabled="record.status === 'Pending'
                  || record.status === 'Running'
                  || actionLoadingId === record.id"
                @select="openRedeploy(record)"
              >
                <RefreshCcw :size="16" />
                Redeploy
              </UiMenuItem>
            </UiMenu>
          </span>
        </div>
      </div>
      <div v-else class="empty-state">
        <strong>No deployments found</strong>
        <span>Push a matching GitHub branch or adjust the filters.</span>
      </div>
    </div>

    <ElPagination
      v-if="total > PAGE_SIZE"
      class="delivery-pagination"
      :current-page="page"
      :page-size="PAGE_SIZE"
      :total="total"
      layout="total, prev, pager, next"
      background
      @current-change="(value: number) => { page = value; load() }"
    />

    <DeliveryRollbackModal
      v-if="!readOnly"
      :open="rollbackOpen"
      :target="rollbackTarget"
      :github-repository-full-name="githubRepositoryFullName"
      @update:open="rollbackOpen = $event"
    />
    <DeliveryRedeployModal
      v-if="!readOnly"
      :open="redeployOpen"
      :record="redeployRecord"
      @update:open="redeployOpen = $event"
    />
  </section>
</template>

<style scoped>
.delivery-records {
  display: grid;
  gap: 14px;
  min-width: 0;
  padding: 4px 0 18px;
}

.delivery-filters {
  display: grid;
  grid-template-columns: minmax(190px, 1fr) 180px minmax(280px, .9fr) 190px 36px;
  align-items: center;
  gap: 8px;
}

.delivery-filters :deep(.el-select__wrapper),
.delivery-filters :deep(.el-date-editor) {
  min-height: 40px;
  border-radius: 9px;
}

.delivery-filters :deep(.el-date-editor) {
  width: 100%;
  box-sizing: border-box;
}

.delivery-list {
  position: relative;
  min-height: 132px;
  overflow: hidden;
  border: 1px solid #e4e4e7;
  border-radius: 11px;
  background: #fff;
}

.delivery-list.has-records {
  min-height: 0;
}

.delivery-list__scroll {
  overflow-x: auto;
}

.delivery-row {
  box-sizing: border-box;
  width: 100%;
  min-width: 1140px;
  min-height: 58px;
  display: grid;
  grid-template-columns: minmax(200px, 1fr) 120px 156px 568px 38px;
  align-items: center;
  gap: 8px;
  padding: 7px 12px;
  border: 0;
  border-bottom: 1px solid #e4e4e7;
  background: #fff;
  color: #27272a;
  text-align: left;
  cursor: pointer;
  transition: background .16s ease;
}

.delivery-row:last-child {
  border-bottom: 0;
}
.delivery-row--skeleton { cursor: default; pointer-events: none; }
.delivery-skeleton-status { display: flex; align-items: center; gap: 8px; }
.delivery-tail--skeleton { display: grid; grid-template-columns: minmax(0, 260px) 132px 152px; gap: 12px; align-items: center; }

.delivery-row:hover,
.delivery-row:focus-visible {
  background: #fafafa;
}

.delivery-row:focus-visible {
  position: relative;
  outline: 2px solid #2563eb;
  outline-offset: -2px;
}

.commit-message {
  overflow: hidden;
  font-size: 14px;
  font-weight: 500;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.deployment-status,
.git-meta,
.push-meta {
  display: flex;
  align-items: center;
}

.delivery-tail {
  min-width: 0;
  display: grid;
  grid-template-columns: minmax(0, 260px) 132px 152px;
  align-items: center;
  gap: 12px;
}

.row-actions {
  display: inline-flex;
  justify-content: flex-end;
}

.row-actions__trigger {
  width: 32px;
  height: 32px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: #52525b;
  cursor: pointer;
}

.row-actions__trigger:hover,
.row-actions__trigger[data-state='open'] {
  background: #f4f4f5;
  color: #27272a;
}

.row-actions__trigger:focus-visible {
  outline: 2px solid #2563eb;
  outline-offset: 2px;
}

.deployment-status {
  gap: 7px;
  font-size: 13px;
}

.deployment-status strong {
  font-weight: 600;
}

.deployment-status > span:last-child {
  color: #71717a;
}

.status-dot {
  width: 9px;
  height: 9px;
  flex: 0 0 auto;
  border-radius: 999px;
  background: #a1a1aa;
}

.status-ready { background: #2dd4bf; }
.status-error { background: #f43f5e; }
.status-running { background: #3b82f6; box-shadow: 0 0 0 4px rgb(59 130 246 / 12%); }
.status-pending { background: #f59e0b; }
.status-canceled { background: #a1a1aa; }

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

.delivery-source-meta {
  grid-column: 1 / 3;
  font-weight: 500;
}

.font-mono {
  font-family: "Geist Mono", monospace;
}

.push-meta {
  min-width: 0;
  justify-content: flex-end;
  gap: 8px;
}

.push-time {
  color: #71717a;
  font-size: 12px;
  white-space: nowrap;
}

.empty-state {
  min-height: 132px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.empty-state {
  flex-direction: column;
  gap: 5px;
  color: #71717a;
  font-size: 13px;
}

.empty-state strong {
  color: #27272a;
  font-size: 14px;
}

.delivery-pagination {
  justify-self: end;
}

@media (max-width: 980px) {
  .delivery-filters {
    grid-template-columns: repeat(2, minmax(0, 1fr)) 36px;
  }
}

@media (max-width: 640px) {
  .delivery-filters {
    grid-template-columns: 1fr 36px;
  }
}
</style>
