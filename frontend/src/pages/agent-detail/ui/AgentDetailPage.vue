<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElButton, ElIcon, ElTooltip } from 'element-plus'
import { ArrowLeft, CopyDocument, EditPen } from '@element-plus/icons-vue'
import AgentDetailShelf from '@/widgets/agent-detail/ui/AgentDetailShelf.vue'
import TerminalSessions from '@/widgets/terminal-sessions/ui/TerminalSessions.vue'
import {
  fetchAgentCommands,
  fetchAgents,
  updateAgentRemark,
  type AgentCommandHistoryItem,
  type AgentInfo,
} from '@/entities/agent'
import { UiFormField, UiInput, UiModal, UiSkeleton } from '@/shared/ui'
import { notify } from '@/shared/lib/uiFeedback'

const props = defineProps<{ deviceId: string }>()

const router = useRouter()
const agent = ref<AgentInfo | null>(null)
const agentLoading = ref(false)
const agentLoaded = ref(false)
const history = ref<AgentCommandHistoryItem[]>([])
const loadingHistory = ref(false)
const historyLoaded = ref(false)
const agentInitialLoading = computed(() => !agentLoaded.value)
const historyInitialLoading = computed(() => !historyLoaded.value)
const terminalRef = ref<InstanceType<typeof TerminalSessions> | null>(null)
let historyTimer: number | undefined
let agentTimer: number | undefined
const POLL_INTERVAL_MS = 15_000

const remarkDialogVisible = ref(false)
const remarkDraft = ref('')
const savingRemark = ref(false)

async function loadAgent() {
  agentLoading.value = true
  try {
    const list = await fetchAgents()
    agent.value = list.find((a) => a.device_id === props.deviceId) ?? null
  } finally {
    agentLoading.value = false
    agentLoaded.value = true
  }
}

async function loadHistory() {
  loadingHistory.value = true
  try {
    history.value = await fetchAgentCommands(props.deviceId)
  } finally {
    loadingHistory.value = false
    historyLoaded.value = true
  }
}

function normalizedRemark(value?: string | null) {
  return (value ?? '').trim()
}

const displayName = computed(() => {
  const remark = normalizedRemark(agent.value?.remark)
  return remark || '未命名服务器'
})

const deviceIdShort = computed(() => {
  const id = props.deviceId
  if (id.length <= 18) return id
  return `${id.slice(0, 8)}…${id.slice(-6)}`
})

const systemSummary = computed(() => {
  const current = agent.value
  if (!current) return ''
  return `${current.osName} ${current.osVersion} · ${current.architecture}`
})

function openRemarkDialog() {
  remarkDraft.value = normalizedRemark(agent.value?.remark)
  remarkDialogVisible.value = true
}

async function saveRemark() {
  if (savingRemark.value) return
  savingRemark.value = true
  try {
    const next = remarkDraft.value.trim()
    await updateAgentRemark(props.deviceId, next)
    if (!agent.value) {
      await loadAgent()
    } else {
      agent.value.remark = next
    }
    notify.success('备注已更新')
    remarkDialogVisible.value = false
  } catch (e) {
    notify.error((e as Error).message || '更新备注失败')
  } finally {
    savingRemark.value = false
  }
}

async function copyDeviceId() {
  try {
    await navigator.clipboard.writeText(props.deviceId)
    notify.success('已复制设备 ID')
  } catch {
    // 简易兜底：不阻塞交互
    notify.warning('复制失败，请手动复制')
  }
}

function goBack() {
  router.push({ name: 'dashboard' })
}

function replayCommand(item: AgentCommandHistoryItem) {
  terminalRef.value?.fillInput(item.command)
}

function applyCommand(command: string) {
  terminalRef.value?.fillInput(command)
}

onMounted(() => {
  loadAgent()
  loadHistory()
  historyTimer = window.setInterval(loadHistory, POLL_INTERVAL_MS)
  // 定期刷新 agent 列表以拿到最新心跳/metrics（当前后端在 /api/agents 聚合）.
  agentTimer = window.setInterval(loadAgent, POLL_INTERVAL_MS)
})

onUnmounted(() => {
  if (historyTimer !== undefined) window.clearInterval(historyTimer)
  if (agentTimer !== undefined) window.clearInterval(agentTimer)
})

watch(
  () => props.deviceId,
  () => {
    agent.value = null
    history.value = []
    agentLoaded.value = false
    historyLoaded.value = false
    void loadAgent()
    void loadHistory()
  },
)
</script>

<template>
  <div class="detail">
    <header class="detail-header">
      <button class="back-btn" @click="goBack">
        <el-icon><ArrowLeft /></el-icon>
        <span>返回</span>
      </button>

      <div class="title-block">
        <template v-if="agentInitialLoading">
          <UiSkeleton width="190px" height="28px" />
          <UiSkeleton width="240px" />
        </template>
        <template v-else>
        <div class="name-row">
          <h1 class="name-title">{{ displayName }}</h1>
          <el-button
            size="small"
            text
            :icon="EditPen"
            class="icon-btn"
            @click="openRemarkDialog"
          >
            编辑
          </el-button>
        </div>

        <div class="id-row">
          <span class="id-label">device</span>
          <el-tooltip :content="props.deviceId" placement="top">
            <span class="id-value">{{ deviceIdShort }}</span>
          </el-tooltip>
          <el-button size="small" text :icon="CopyDocument" class="icon-btn" @click="copyDeviceId">
            复制
          </el-button>
        </div>
        <div v-if="agent" class="system-row">
          <span class="id-label">system</span>
          <span class="system-value">{{ systemSummary }}</span>
          <span class="kernel-value">kernel {{ agent.kernelVersion }}</span>
        </div>
        </template>
      </div>
    </header>

    <main class="detail-main">
      <AgentDetailShelf
        :device-id="deviceId"
        :history="history"
        :loading-history="loadingHistory"
        :history-initial-loading="historyInitialLoading"
        @refresh-history="loadHistory"
        @replay-command="replayCommand"
        @apply-command="applyCommand"
        @edit-remark="openRemarkDialog"
      />

      <section class="console">
        <TerminalSessions
          ref="terminalRef"
          :device-id="deviceId"
          :cpu-percent="agent?.cpuPercent ?? null"
          :mem-percent="agent?.memPercent ?? null"
          :mem-used="agent?.memUsed ?? null"
          :mem-total="agent?.memTotal ?? null"
        />
      </section>
    </main>

    <UiModal
      v-model:open="remarkDialogVisible"
      title="编辑服务器名称"
      description="设备 ID 会作为副标题保留。"
      :busy="savingRemark"
      :dirty="remarkDraft !== normalizedRemark(agent?.remark)"
      confirm-text="保存更改"
      @confirm="saveRemark"
    >
      <div class="remark-dialog-body">
        <UiFormField label="名称或备注" description="留空会显示为“未命名服务器”。">
          <UiInput
            v-model="remarkDraft"
            maxlength="80"
            show-word-limit
            clearable
            placeholder="例如：DB-Master / Web-Node-1"
          />
        </UiFormField>
      </div>
    </UiModal>
  </div>
</template>

<style scoped>
.detail {
  min-height: 100%;
  display: flex;
  flex-direction: column;
  padding: 20px 24px 24px;
  box-sizing: border-box;
  gap: 16px;
}

.detail-header {
  display: grid;
  grid-template-columns: auto 1fr;
  align-items: center;
  gap: 18px;
}

.back-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px 6px 8px;
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 999px;
  color: #334155;
  font-size: 13px;
  cursor: pointer;
  transition: border-color 0.15s, color 0.15s;
}

.back-btn:hover {
  border-color: #2563eb;
  color: #2563eb;
}

.title-block {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.system-row {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  color: #475569;
  font-size: 12px;
}

.system-value, .kernel-value {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.system-value { color: #334155; font-family: var(--app-font-mono); }
.kernel-value { color: #64748b; }

.name-row {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.name-title {
  margin: 0;
  font-family: var(--app-font-sans);
  font-weight: 650;
  font-size: 24px;
  color: #0f172a;
  line-height: 1.2;
  letter-spacing: -0.2px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  min-width: 0;
}
.icon-btn {
  --el-button-text-color: #64748b;
  --el-button-hover-text-color: #2563eb;
}
.id-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 2px;
  min-width: 0;
}
.id-label {
  font-family: var(--app-font-mono);
  font-size: 10px;
  letter-spacing: 1.6px;
  text-transform: uppercase;
  color: #94a3b8;
}
.id-value {
  font-family: var(--app-font-mono);
  font-size: 12px;
  color: #334155;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  min-width: 0;
}
.remark-dialog-body {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.remark-hint {
  font-size: 12px;
  color: #94a3b8;
}
.dialog-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}

.detail-main {
  flex: 1;
  display: grid;
  grid-template-columns: 360px 1fr;
  gap: 16px;
  min-height: 0;
}

.console {
  min-height: 0;
  display: flex;
  flex-direction: column;
}
</style>
