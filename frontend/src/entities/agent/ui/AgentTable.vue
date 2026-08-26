<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { storeToRefs } from 'pinia'
import {
  ElButton,
  ElEmpty,
  ElTable,
  ElTableColumn,
  ElTag,
  ElTooltip,
} from 'element-plus'
import { EditPen, Refresh } from '@element-plus/icons-vue'
import { ChevronRight, LayoutGrid, LayoutList } from 'lucide-vue-next'
import { notify } from '@/shared/lib/uiFeedback'
import { useAgentStore } from '@/entities/agent/model/agentStore'
import { formatRelative, heartbeatLevel } from '@/shared/lib/time'
import type { AgentInfo } from '@/entities/agent'
import { UiFormField, UiInput, UiModal, UiSkeleton } from '@/shared/ui'
import AgentOsIcon from './AgentOsIcon.vue'

type ViewMode = 'card' | 'list'

const store = useAgentStore()
const { agents, loading } = storeToRefs(store)
const viewMode = ref<ViewMode>('card')
const loaded = ref(agents.value.length > 0)
const initialLoading = computed(() => !loaded.value)

// Trigger relative-time updates without polling the API.
const tick = ref(0)
let timer: number | undefined

const editingAgent = ref<AgentInfo | null>(null)
const remarkDialogVisible = ref(false)
const remarkDraft = ref('')
const savingRemark = ref(false)

async function refresh() {
  try {
    await store.refresh()
  } finally {
    loaded.value = true
  }
}

onMounted(() => {
  refresh()
  timer = window.setInterval(() => {
    tick.value++
  }, 1_000)
})

onUnmounted(() => {
  if (timer !== undefined) window.clearInterval(timer)
})

function normalizedRemark(value?: string | null) {
  return (value ?? '').trim()
}

function displayName(row: AgentInfo) {
  return normalizedRemark(row.remark) || row.device_id
}

function startEditRemark(row: AgentInfo) {
  if (savingRemark.value) return
  editingAgent.value = row
  remarkDraft.value = normalizedRemark(row.remark)
  remarkDialogVisible.value = true
}

async function saveRemark() {
  const row = editingAgent.value
  if (!row || savingRemark.value) return
  const value = normalizedRemark(remarkDraft.value)
  if (value.length > 100) {
    notify.warning('备注最多 100 字')
    return
  }

  savingRemark.value = true
  try {
    await store.updateRemark(row.device_id, value)
    remarkDialogVisible.value = false
    editingAgent.value = null
    remarkDraft.value = ''
    notify.success('服务器名称已保存')
  } catch {
    notify.error('保存失败，请重试')
  } finally {
    savingRemark.value = false
  }
}

const remarkDialogDirty = computed(
  () => remarkDraft.value !== normalizedRemark(editingAgent.value?.remark),
)

function systemLabel(row: AgentInfo) {
  return `${row.osName} ${row.osVersion} · ${row.architecture}`
}

function osLabel(row: AgentInfo) {
  if (row.osFamily === 'darwin') return 'macOS'
  if (row.osFamily === 'windows') return 'Windows'
  if (row.osFamily === 'linux') return 'Linux'
  return row.osName || '未知系统'
}

function agentStatus(row: AgentInfo) {
  return row.online ? '运行中' : '已离线'
}

function heartbeatTagType(iso?: string | null): 'success' | 'warning' | 'danger' {
  const level = heartbeatLevel(iso)
  if (level === 'green') return 'success'
  if (level === 'yellow') return 'warning'
  return 'danger'
}

function formatHeartbeat(iso?: string | null) {
  void tick.value
  return formatRelative(iso)
}

function formatCpuUsage(value?: number | null) {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  return `${Math.round(value)}%`
}

function formatBytes(value?: number | null) {
  if (value === null || value === undefined || value < 0) return null
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let index = 0
  let amount = value
  while (amount >= 1024 && index < units.length - 1) {
    amount /= 1024
    index++
  }
  return `${amount >= 10 || index === 0 ? Math.round(amount) : amount.toFixed(1)} ${units[index]}`
}

function memoryDetail(row: AgentInfo) {
  const used = formatBytes(row.memUsed)
  const total = formatBytes(row.memTotal)
  return used && total ? `${used} / ${total}` : null
}
</script>

<template>
  <div class="agent-table">
    <div class="agent-toolbar">
      <div class="agent-toolbar-right">
        <el-button size="small" :icon="Refresh" :loading="loading" @click="refresh">刷新</el-button>
        <div class="view-switch" role="group" aria-label="服务器展示方式">
          <button
            class="view-switch__button"
            :class="{ 'view-switch__button--active': viewMode === 'card' }"
            type="button"
            aria-label="卡片视图"
            :aria-pressed="viewMode === 'card'"
            @click="viewMode = 'card'"
          >
            <LayoutGrid :size="16" aria-hidden="true" />
            <span>卡片</span>
          </button>
          <button
            class="view-switch__button"
            :class="{ 'view-switch__button--active': viewMode === 'list' }"
            type="button"
            aria-label="列表视图"
            :aria-pressed="viewMode === 'list'"
            @click="viewMode = 'list'"
          >
            <LayoutList :size="16" aria-hidden="true" />
            <span>列表</span>
          </button>
        </div>
      </div>
    </div>

    <div v-if="initialLoading" class="agent-card-skeleton" aria-hidden="true">
      <div v-for="card in 6" :key="card" class="agent-card-skeleton__item">
        <UiSkeleton variant="circle" width="40px" height="40px" />
        <div class="agent-card-skeleton__lines">
          <UiSkeleton :width="card % 2 ? '72%' : '84%'" />
          <UiSkeleton width="40%" />
        </div>
      </div>
    </div>

    <el-empty v-else-if="agents.length === 0" description="暂无服务器" :image-size="64" />

    <div v-else-if="viewMode === 'card'" class="agent-card-grid">
      <article
        v-for="agent in agents"
        :key="agent.device_id"
        class="agent-card"
      >
        <div class="agent-card__topline">
          <span class="agent-card__os-icon" :class="`agent-card__os-icon--${agent.osFamily}`">
            <AgentOsIcon :family="agent.osFamily" :size="21" />
          </span>
          <div class="agent-card__identity">
            <div class="agent-card__name-row">
              <router-link
                :to="{ name: 'agent-detail', params: { deviceId: agent.device_id } }"
                class="agent-card__name"
                :title="displayName(agent)"
              >
                {{ displayName(agent) }}
              </router-link>
              <button
                class="agent-card__name-edit"
                type="button"
                :aria-label="`编辑 ${displayName(agent)} 的名称`"
                @click="startEditRemark(agent)"
              >
                <EditPen aria-hidden="true" />
              </button>
            </div>
            <span class="agent-card__status" :class="agent.online ? 'agent-card__status--online' : 'agent-card__status--offline'">
              <i />{{ agentStatus(agent) }}
            </span>
          </div>
        </div>

        <div class="agent-card__details">
          <div class="agent-card__resource">
            <span>CPU</span>
            <strong>{{ formatCpuUsage(agent.cpuPercent) }}</strong>
            <i class="agent-card__resource-divider" aria-hidden="true" />
            <span>内存</span>
            <strong>{{ memoryDetail(agent) ?? '—' }}</strong>
          </div>
          <span class="agent-card__id" :title="agent.device_id">设备 ID：{{ agent.device_id }}</span>
          <span class="agent-card__system" :title="systemLabel(agent)">{{ osLabel(agent) }} · {{ agent.architecture }}</span>
        </div>

        <footer class="agent-card__footer">
          <span>上次心跳</span>
          <el-tag :type="heartbeatTagType(agent.lastHeartbeat)" size="small" effect="plain">
            {{ formatHeartbeat(agent.lastHeartbeat) }}
          </el-tag>
          <router-link
            :to="{ name: 'agent-detail', params: { deviceId: agent.device_id } }"
            class="agent-card__detail-link"
            :aria-label="`前往 ${displayName(agent)} 的详情页`"
          >
            前往
            <ChevronRight :size="15" aria-hidden="true" />
          </router-link>
        </footer>
      </article>
    </div>

    <el-table
      v-else
      :data="agents"
      size="small"
      stripe
      class="agent-list-table"
    >
      <el-table-column label="服务器" min-width="270">
        <template #default="{ row }: { row: AgentInfo }">
          <div class="agent-list-name">
            <span class="agent-list-name__os" :class="`agent-card__os-icon--${row.osFamily}`">
              <AgentOsIcon :family="row.osFamily" :size="17" />
            </span>
            <div class="agent-list-name__content">
              <div class="agent-list-name__title">
                <router-link :to="{ name: 'agent-detail', params: { deviceId: row.device_id } }" class="agent-list-name__link">
                  {{ displayName(row) }}
                </router-link>
                <button
                  class="agent-list-name__edit"
                  type="button"
                  :aria-label="`编辑 ${displayName(row)} 的名称`"
                  @click="startEditRemark(row)"
                >
                  <EditPen aria-hidden="true" />
                </button>
              </div>
              <span class="agent-list-name__id">{{ row.device_id }}</span>
            </div>
          </div>
        </template>
      </el-table-column>

      <el-table-column label="系统 / 架构" min-width="220">
        <template #default="{ row }: { row: AgentInfo }">
          <el-tooltip :content="`${row.osFamily} · ${row.kernelVersion}`" placement="top">
            <span class="agent-list-system">{{ systemLabel(row) }}</span>
          </el-tooltip>
        </template>
      </el-table-column>

      <el-table-column label="状态" width="116">
        <template #default="{ row }: { row: AgentInfo }">
          <span class="agent-card__status" :class="row.online ? 'agent-card__status--online' : 'agent-card__status--offline'">
            <i />{{ agentStatus(row) }}
          </span>
        </template>
      </el-table-column>

      <el-table-column label="CPU" width="100">
        <template #default="{ row }: { row: AgentInfo }">
          {{ formatCpuUsage(row.cpuPercent) }}
        </template>
      </el-table-column>

      <el-table-column label="内存" width="150">
        <template #default="{ row }: { row: AgentInfo }">
          {{ memoryDetail(row) ?? '—' }}
        </template>
      </el-table-column>

      <el-table-column label="最近心跳" width="150">
        <template #default="{ row }: { row: AgentInfo }">
          <el-tag :type="heartbeatTagType(row.lastHeartbeat)" size="small" effect="plain">{{ formatHeartbeat(row.lastHeartbeat) }}</el-tag>
        </template>
      </el-table-column>

    </el-table>

    <UiModal
      v-model:open="remarkDialogVisible"
      title="编辑服务器名称"
      :busy="savingRemark"
      :dirty="remarkDialogDirty"
      confirm-text="保存"
      @confirm="saveRemark"
    >
      <UiFormField label="服务器名称" description="留空时将显示设备 ID。">
        <UiInput
          v-model="remarkDraft"
          maxlength="100"
          show-word-limit
          clearable
          placeholder="例如：DB-Master / Web-Node-1"
          @keyup.enter="saveRemark"
        />
      </UiFormField>
    </UiModal>
  </div>
</template>

<style scoped>
.agent-table { min-width: 0; }
.agent-toolbar { display: flex; justify-content: flex-end; margin-bottom: 16px; }
.agent-toolbar-right { display: flex; align-items: center; gap: 14px; }
.view-switch { display: inline-flex; padding: 3px; border: 1px solid #e2e8f0; border-radius: 7px; background: #f8fafc; }
.view-switch__button { display: inline-flex; align-items: center; gap: 5px; min-height: 28px; padding: 0 8px; border: 0; border-radius: 5px; color: #64748b; background: transparent; font: inherit; font-size: 12px; cursor: pointer; transition: background .15s, color .15s, box-shadow .15s; }
.view-switch__button:hover { color: #1e3a8a; }
.view-switch__button--active { color: #1d4ed8; background: #fff; box-shadow: 0 1px 2px rgba(15, 23, 42, .1); }
.agent-card-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(380px, 1fr)); gap: 16px; }
.agent-card { display: flex; flex-direction: column; min-height: 224px; overflow: hidden; border: 1px solid #e2e8f0; border-radius: 10px; background: #fff; box-shadow: 0 1px 2px rgba(15, 23, 42, .04); transition: border-color .15s, box-shadow .15s, transform .15s; }
.agent-card:hover { border-color: #bfdbfe; box-shadow: 0 8px 20px rgba(15, 23, 42, .08); transform: translateY(-1px); }
.agent-card__topline { display: flex; align-items: center; gap: 10px; padding: 18px 18px 14px; }
.agent-card__os-icon, .agent-list-name__os { display: grid; place-items: center; flex: none; width: 38px; height: 38px; border-radius: 9px; color: #2563eb; background: #eff6ff; }
.agent-card__os-icon--darwin { color: #4b5563; background: #f3f4f6; }
.agent-card__os-icon--windows { color: #2563eb; background: #eff6ff; }
.agent-card__os-icon--linux { color: #b45309; background: #fffbeb; }
.agent-card__os-icon--unknown { color: #64748b; background: #f8fafc; }
.agent-card__identity { flex: 1; min-width: 0; }
.agent-card__name-row, .agent-list-name__title { display: flex; align-items: center; gap: 6px; min-width: 0; }
.agent-card__name, .agent-list-name__link { display: block; overflow: hidden; color: #172033; font-size: 14px; font-weight: 600; line-height: 21px; text-decoration: none; text-overflow: ellipsis; white-space: nowrap; }
.agent-card__name:hover, .agent-list-name__link:hover { color: #2563eb; }
.agent-card__name-edit, .agent-list-name__edit { display: inline-grid; place-items: center; flex: none; width: 25px; height: 25px; padding: 0; border: 0; color: #94a3b8; background: transparent; cursor: pointer; }
.agent-card__name-edit { opacity: 0; pointer-events: none; transition: opacity .15s, color .15s; }
.agent-card__identity:hover .agent-card__name-edit, .agent-card__name-edit:focus-visible { opacity: 1; pointer-events: auto; }
.agent-card__name-edit:hover, .agent-list-name__edit:hover { color: #2563eb; }
.agent-card__name-edit :deep(svg), .agent-list-name__edit :deep(svg) { width: 15px; height: 15px; }
.agent-card__system { display: block; margin-top: 2px; overflow: hidden; color: #94a3b8; font-family: var(--app-font-mono); font-size: 11px; line-height: 17px; text-overflow: ellipsis; white-space: nowrap; }
.agent-card__status { display: inline-flex; align-items: center; gap: 5px; flex: none; margin-top: 2px; color: #64748b; font-size: 11px; line-height: 17px; white-space: nowrap; }
.agent-card__status i { box-sizing: border-box; width: 9px; height: 9px; border: 2px solid currentColor; border-radius: 50%; background: #fff; }
.agent-card__status--online { color: #16a34a; }
.agent-card__status--offline { color: #94a3b8; }
.agent-card__details { flex: 1; padding: 4px 18px 16px; }
.agent-card__resource { display: flex; align-items: center; gap: 7px; margin-bottom: 14px; color: #64748b; font-size: 12px; }
.agent-card__resource strong { color: #475569; font-size: 12px; font-weight: 500; }
.agent-card__resource-divider { width: 1px; height: 13px; margin: 0 3px; background: #dbe3ee; }
.agent-card__id { display: block; overflow: hidden; color: #64748b; font-family: var(--app-font-mono); font-size: 11px; line-height: 18px; text-overflow: ellipsis; white-space: nowrap; }
.agent-card__footer { display: flex; align-items: center; gap: 8px; min-height: 48px; padding: 0 18px; border-top: 1px solid #eef2f7; color: #94a3b8; font-size: 12px; }
.agent-card__footer > .el-tag { margin-right: auto; }
.agent-card__detail-link { display: inline-flex; align-items: center; gap: 2px; color: #64748b; font-size: 12px; text-decoration: none; transition: color .15s; }
.agent-card__detail-link:hover { color: #2563eb; }
.agent-card-skeleton { display: grid; grid-template-columns: repeat(auto-fill, minmax(380px, 1fr)); gap: 16px; }
.agent-card-skeleton__item { display: flex; gap: 12px; min-height: 236px; padding: 18px; border: 1px solid #e2e8f0; border-radius: 10px; background: #fff; }
.agent-card-skeleton__lines { width: 100%; padding-top: 4px; }
.agent-list-name { display: flex; align-items: center; gap: 9px; min-width: 0; }
.agent-list-name__content { min-width: 0; }
.agent-list-name__os { width: 30px; height: 30px; border-radius: 7px; }
.agent-list-name__id { display: block; overflow: hidden; max-width: 205px; margin-top: 2px; color: #94a3b8; font-family: var(--app-font-mono); font-size: 11px; text-overflow: ellipsis; white-space: nowrap; }
.agent-list-system { color: #475569; font-family: var(--app-font-mono); font-size: 11px; }
@media (max-width: 720px) {
  .agent-toolbar { align-items: flex-start; flex-direction: column; }
  .agent-toolbar-right { width: 100%; justify-content: space-between; }
  .agent-card-grid, .agent-card-skeleton { grid-template-columns: 1fr; }
}
</style>
