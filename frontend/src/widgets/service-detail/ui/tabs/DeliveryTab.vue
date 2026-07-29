<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  ElDatePicker,
  ElOption,
  ElPagination,
  ElSelect,
} from 'element-plus'
import {
  GitBranch,
  GitCommitHorizontal,
  Plus,
  Settings,
} from 'lucide-vue-next'
import {
  fetchDeliveryRecords,
  type DeliveryRecord,
  type DeliveryRecordFacets,
  type DeliveryRecordStatus,
} from '@/entities/delivery'
import type { ContainerStatus } from '@/entities/service'
import { formatDateTime } from '@/shared/lib/time'
import { UiEnvironmentBadge, UiMenu, UiMenuItem } from '@/shared/ui'
import { currentDeliveryRecordIds } from '../../model/currentDeliveryRecords'

const props = defineProps<{
  projectId: string
  serviceId: string
  environmentStatuses: Record<string, ContainerStatus | null>
}>()
const router = useRouter()
const PAGE_SIZE = 10
const ALL_BRANCHES_OPTION = '__all_branches__'
const ALL_ENVIRONMENTS_OPTION = '__all_environments__'
const ALL_STATUSES_OPTION = '__all_statuses__'

const records = ref<DeliveryRecord[]>([])
const facets = ref<DeliveryRecordFacets>({
  branches: [],
  environments: [],
  statuses: ['Ready', 'Error', 'Running', 'Pending', 'Canceled'],
})
const page = ref(1)
const total = ref(0)
const loading = ref(false)
const selectedBranches = ref<string[]>([])
const selectedEnvironments = ref<string[]>([])
const selectedStatuses = ref<DeliveryRecordStatus[]>([])
const dateRange = ref<[Date, Date] | null>(null)
let pollingTimer: number | undefined

const hasActiveRecords = computed(() => records.value.some(
  record => record.status === 'Pending' || record.status === 'Running',
))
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

function initials(username: string) {
  return (username || '?').slice(0, 2).toUpperCase()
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
  if (loading.value) return
  if (showLoading) loading.value = true
  try {
    const result = await fetchDeliveryRecords(props.projectId, props.serviceId, {
      page: page.value,
      pageSize: PAGE_SIZE,
      branches: selectedBranches.value,
      environments: selectedEnvironments.value,
      statuses: selectedStatuses.value,
      pushedFrom: dateRange.value ? rangeBoundary(dateRange.value[0], false) : undefined,
      pushedTo: dateRange.value ? rangeBoundary(dateRange.value[1], true) : undefined,
    })
    records.value = result.items
    total.value = result.total
    facets.value = result.facets
    syncPolling()
  } finally {
    if (showLoading) loading.value = false
  }
}

function resetAndLoad() {
  page.value = 1
  void load()
}

function clearBranchesWhenAllSelected(values: string[]) {
  if (values.includes(ALL_BRANCHES_OPTION)) selectedBranches.value = []
}

function clearEnvironmentsWhenAllSelected(values: string[]) {
  if (values.includes(ALL_ENVIRONMENTS_OPTION)) selectedEnvironments.value = []
}

function clearStatusesWhenAllSelected(values: string[]) {
  if (values.includes(ALL_STATUSES_OPTION)) selectedStatuses.value = []
}

function openRecord(record: DeliveryRecord) {
  router.push({
    name: 'delivery-detail',
    params: { deliveryTargetId: record.id },
  })
}

function openSettings() {
  router.push({
    name: 'service-detail',
    params: { projectId: props.projectId, serviceId: props.serviceId },
    query: { tab: 'config', settings: 'build-and-deployment' },
  })
}

watch(
  [selectedBranches, selectedEnvironments, selectedStatuses, dateRange],
  resetAndLoad,
  { deep: true },
)
watch(() => [props.projectId, props.serviceId], resetAndLoad)
onMounted(() => void load())
onBeforeUnmount(() => {
  if (pollingTimer !== undefined) window.clearInterval(pollingTimer)
})
</script>

<template>
  <section class="delivery-records">
    <div class="delivery-filters">
      <ElSelect
        v-model="selectedBranches"
        multiple
        collapse-tags
        collapse-tags-tooltip
        clearable
        placeholder="All branches"
        aria-label="Filter by branch"
        @change="clearBranchesWhenAllSelected"
      >
        <ElOption label="All branches" :value="ALL_BRANCHES_OPTION" />
        <ElOption v-for="branch in facets.branches" :key="branch" :label="branch" :value="branch" />
      </ElSelect>
      <ElSelect
        v-model="selectedEnvironments"
        multiple
        collapse-tags
        collapse-tags-tooltip
        clearable
        placeholder="All Environments"
        aria-label="Filter by environment"
        @change="clearEnvironmentsWhenAllSelected"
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
      <ElSelect
        v-model="selectedStatuses"
        multiple
        collapse-tags
        collapse-tags-tooltip
        clearable
        placeholder="All statuses"
        aria-label="Filter by status"
        @change="clearStatusesWhenAllSelected"
      >
        <ElOption label="All statuses" :value="ALL_STATUSES_OPTION" />
        <ElOption
          v-for="status in facets.statuses"
          :key="status"
          :label="status"
          :value="status"
        />
      </ElSelect>
      <UiMenu trigger-label="Deployment actions">
        <UiMenuItem @select="openSettings">
          <Settings :size="16" />
          Settings
        </UiMenuItem>
        <UiMenuItem disabled>
          <Plus :size="16" />
          Create Deployment
        </UiMenuItem>
      </UiMenu>
    </div>

    <div class="delivery-list" :class="{ 'is-loading': loading }" aria-live="polite">
      <div v-if="records.length" class="delivery-list__scroll">
        <button
          v-for="record in records"
          :key="record.id"
          type="button"
          class="delivery-row"
          @click="openRecord(record)"
        >
          <span class="commit-message" :title="record.commit_message">
            {{ record.commit_message || `Commit ${record.commit_sha.slice(0, 7)}` }}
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
          <span class="git-meta font-mono">
            <GitCommitHorizontal :size="15" />
            {{ record.commit_sha.slice(0, 7) }}
          </span>
          <span class="git-meta font-mono">
            <GitBranch :size="15" />
            {{ record.git_branch }}
          </span>
          <span class="push-meta">
            <span class="push-time">{{ formatDateTime(record.pushed_at) }}</span>
            <span class="author" :title="record.github_username">
              <span class="avatar-stack">
                <span class="avatar-fallback">{{ initials(record.github_username) }}</span>
                <img
                  v-if="record.github_avatar_url"
                  :src="record.github_avatar_url"
                  :alt="`${record.github_username} avatar`"
                  @error="($event.currentTarget as HTMLImageElement).remove()"
                >
              </span>
              <span>{{ record.github_username || 'GitHub' }}</span>
            </span>
          </span>
        </button>
      </div>
      <div v-else-if="!loading" class="empty-state">
        <strong>No deployments found</strong>
        <span>Push a matching GitHub branch or adjust the filters.</span>
      </div>
      <div v-if="loading" class="loading-state">Loading deployments…</div>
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
  grid-template-columns: minmax(190px, 1fr) 180px minmax(280px, .9fr) 150px 36px;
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

.delivery-list.is-loading {
  opacity: .72;
}

.delivery-list__scroll {
  overflow-x: auto;
}

.delivery-row {
  width: 100%;
  min-width: 1080px;
  min-height: 64px;
  display: grid;
  grid-template-columns: minmax(290px, 2fr) 180px 125px 104px 155px minmax(205px, .8fr);
  align-items: center;
  gap: 14px;
  padding: 11px 16px;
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
.author,
.push-meta {
  display: flex;
  align-items: center;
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
  gap: 7px;
  color: #52525b;
  font-size: 13px;
}

.git-meta svg {
  flex: 0 0 auto;
}

.font-mono {
  font-family: "Geist Mono", monospace;
}

.push-meta {
  min-width: 0;
  justify-content: flex-end;
  gap: 12px;
}

.push-time {
  color: #71717a;
  font-size: 12px;
  white-space: nowrap;
}

.author {
  min-width: 0;
  gap: 7px;
  color: #52525b;
  font-size: 12px;
}

.avatar-stack,
.author img,
.avatar-fallback {
  width: 26px;
  height: 26px;
  flex: 0 0 auto;
  border: 1px solid #e4e4e7;
  border-radius: 999px;
}

.author img {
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

.author > span:last-child {
  max-width: 80px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.empty-state,
.loading-state {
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

.loading-state {
  position: absolute;
  inset: 0;
  background: rgb(255 255 255 / 76%);
  color: #71717a;
  font-size: 13px;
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
