<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
import {
  Check,
  ChevronDown,
  ChevronRight,
  Circle,
  CircleAlert,
  LoaderCircle,
  Minus,
} from 'lucide-vue-next'
import type { WorkflowNodeRun } from '@/entities/workflow'
import { workflowStepLabel } from '../model/deliveryDetail'

const props = defineProps<{
  steps: WorkflowNodeRun[]
  output: (step: WorkflowNodeRun) => string
  emptyText: string
}>()

const expandedStepIds = ref<string[]>([])
const automaticallyExpandedStepIds = new Set<string>()
const now = ref(Date.now())
const logElements = new Map<string, HTMLElement>()
let durationTimer: number | undefined

const ACTIVE_STATUSES = new Set([
  'Running',
  'WaitingExternal',
  'WaitingRetry',
  'WaitingChild',
])

function isExpanded(stepId: string) {
  return expandedStepIds.value.includes(stepId)
}

function toggle(stepId: string) {
  expandedStepIds.value = isExpanded(stepId)
    ? expandedStepIds.value.filter(id => id !== stepId)
    : [...expandedStepIds.value, stepId]
}

function isActive(status: string) {
  return ACTIVE_STATUSES.has(status)
}

function stepIcon(status: string) {
  if (status === 'Succeeded') return Check
  if (status === 'Failed' || status === 'Cancelled') return CircleAlert
  if (status === 'Skipped') return Minus
  if (isActive(status)) return LoaderCircle
  return Circle
}

function stepDuration(step: WorkflowNodeRun) {
  if (!step.started_at) return ''
  const start = new Date(step.started_at).getTime()
  const finish = step.finished_at
    ? new Date(step.finished_at).getTime()
    : now.value
  const seconds = Math.max(0, Math.round((finish - start) / 1000))
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const remaining = seconds % 60
  if (hours) return `${hours}h ${minutes}m ${remaining}s`
  if (minutes) return `${minutes}m ${remaining}s`
  return `${remaining}s`
}

function setLogElement(stepId: string, element: unknown) {
  if (element instanceof HTMLElement) logElements.set(stepId, element)
  else logElements.delete(stepId)
}

function scrollRunningLogsToEnd() {
  void nextTick(() => {
    for (const step of props.steps) {
      if (!isActive(step.status) || !isExpanded(step.id)) continue
      const element = logElements.get(step.id)
      if (element) element.scrollTop = element.scrollHeight
    }
  })
}

function syncDurationTimer() {
  const hasActiveStep = props.steps.some(step => isActive(step.status))
  if (hasActiveStep && durationTimer === undefined) {
    durationTimer = window.setInterval(() => {
      now.value = Date.now()
    }, 1000)
  } else if (!hasActiveStep && durationTimer !== undefined) {
    window.clearInterval(durationTimer)
    durationTimer = undefined
  }
}

watch(
  () => props.steps.map(step => `${step.id}:${step.status}`).join('|'),
  () => {
    const activeIds = props.steps.filter(step => isActive(step.status)).map(step => step.id)
    const activeIdSet = new Set(activeIds)
    expandedStepIds.value = expandedStepIds.value.filter(
      id => !automaticallyExpandedStepIds.has(id) || activeIdSet.has(id),
    )
    for (const id of [...automaticallyExpandedStepIds]) {
      if (!activeIdSet.has(id)) automaticallyExpandedStepIds.delete(id)
    }
    for (const id of activeIds) {
      automaticallyExpandedStepIds.add(id)
    }
    expandedStepIds.value = [...new Set([...expandedStepIds.value, ...activeIds])]
    syncDurationTimer()
    scrollRunningLogsToEnd()
  },
  { immediate: true },
)

watch(
  () => props.steps.map(step => `${step.id}:${props.output(step).length}`).join('|'),
  scrollRunningLogsToEnd,
  { flush: 'post' },
)

onBeforeUnmount(() => {
  if (durationTimer !== undefined) window.clearInterval(durationTimer)
})
</script>

<template>
  <div class="workflow-steps" role="list">
    <section
      v-for="step in steps"
      :key="step.id"
      class="workflow-step"
      :class="[
        `workflow-step--${step.status.toLowerCase()}`,
        { 'workflow-step--expanded': isExpanded(step.id) },
      ]"
      role="listitem"
    >
      <button
        class="workflow-step__header"
        type="button"
        :aria-expanded="isExpanded(step.id)"
        @click="toggle(step.id)"
      >
        <span class="workflow-step__chevron" aria-hidden="true">
          <ChevronDown v-if="isExpanded(step.id)" :size="17" />
          <ChevronRight v-else :size="17" />
        </span>
        <span class="workflow-step__state" :title="step.status" aria-hidden="true">
          <component
            :is="stepIcon(step.status)"
            :size="15"
            :class="{ spinning: isActive(step.status) }"
          />
        </span>
        <strong>{{ workflowStepLabel(step.key) }}</strong>
        <span v-if="isActive(step.status)" class="workflow-step__status">{{ step.status }}</span>
        <time v-if="stepDuration(step)">{{ stepDuration(step) }}</time>
      </button>
      <div v-if="isExpanded(step.id)" class="workflow-step__output">
        <pre
          v-if="output(step)"
          :ref="element => setLogElement(step.id, element)"
        >{{ output(step) }}</pre>
        <div v-else class="workflow-step__empty">{{ emptyText }}</div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.workflow-steps {
  display: grid;
  gap: 2px;
}

.workflow-step {
  overflow: hidden;
  border-radius: 6px;
}

.workflow-step__header {
  width: 100%;
  min-height: 48px;
  display: grid;
  grid-template-columns: 18px 22px minmax(0, 1fr) auto auto;
  align-items: center;
  gap: 9px;
  padding: 0 14px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: #344054;
  text-align: left;
  cursor: pointer;
}

.workflow-step__header:hover,
.workflow-step--expanded .workflow-step__header {
  background: #e9edf2;
  color: #101828;
}

.workflow-step__chevron {
  display: inline-flex;
  color: #667085;
}

.workflow-step__state {
  width: 20px;
  height: 20px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: #98a2b3;
}

.workflow-step--succeeded .workflow-step__state {
  border-radius: 50%;
  background: #667085;
  color: #fff;
}

.workflow-step--running .workflow-step__state,
.workflow-step--waitingexternal .workflow-step__state,
.workflow-step--waitingretry .workflow-step__state,
.workflow-step--waitingchild .workflow-step__state {
  color: #b98313;
}

.workflow-step--failed .workflow-step__state,
.workflow-step--cancelled .workflow-step__state {
  border-radius: 50%;
  background: #d92d20;
  color: #fff;
}

.workflow-step--skipped .workflow-step__state {
  border-radius: 50%;
  background: #f2f4f7;
}

.workflow-step__header strong {
  overflow: hidden;
  font-size: 13px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.workflow-step__status {
  color: #9a6700;
  font-size: 12px;
}

.workflow-step__header time {
  min-width: 58px;
  color: #667085;
  font-size: 12px;
  text-align: right;
}

.workflow-step__output {
  padding: 6px 16px 16px 57px;
}

.workflow-step__output pre {
  max-height: 460px;
  margin: 0;
  overflow: auto;
  padding: 0;
  border: 0;
  background: transparent;
  color: #344054;
  font-family: 'Geist Mono', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 12px;
  line-height: 1.65;
  white-space: pre-wrap;
  word-break: break-word;
}

.workflow-step__empty {
  padding: 4px 0;
  color: #667085;
  font-size: 12px;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.spinning {
  animation: spin 1s linear infinite;
}

@media (max-width: 720px) {
  .workflow-step__header {
    grid-template-columns: 18px 22px minmax(0, 1fr) auto;
  }

  .workflow-step__status {
    display: none;
  }

  .workflow-step__output {
    padding-left: 14px;
  }
}
</style>
