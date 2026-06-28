<script setup lang="ts">
import { Check, LoaderCircle, Minus, X } from 'lucide-vue-next'
import type { BuildPrecheck } from '@/features/services/create/api/serviceBuildPrecheckApi'
import { displayGroupStatus } from '../model/serviceBuildPrecheck'

defineProps<{
  precheck: BuildPrecheck | null
  state: 'idle' | 'running' | 'passed' | 'failed' | 'stale'
  disabled: boolean
}>()

const emit = defineEmits<{ check: [] }>()

const groupLabels: Record<string, string> = {
  agent: 'Agent 检查',
  git: 'Git 检查',
  build: '构建检查',
}
const itemLabels: Record<string, string> = {
  agent_online: 'Agent 是否在线',
  docker_available: 'Agent Docker 是否可用',
  buildx_available: '是否支持 buildx',
  git_accessible: 'Git 仓库是否可被构建 Agent 访问',
  git_ref_exists: '分支 / Tag 是否存在',
  git_checkout: '代码是否可以正常拉取',
  dockerfile_exists: 'Dockerfile 是否存在',
  context_directory_exists: '构建上下文是否存在且为目录',
  dockerfile_context_compatible: 'Dockerfile 与构建上下文是否匹配',
}
const statusLabels: Record<string, string> = {
  Pending: '等待',
  Running: '检查中',
  Succeeded: '通过',
  Failed: '失败',
  Skipped: '跳过',
}
const stateLabels = {
  idle: '未检查',
  running: '检查中',
  passed: '检查通过',
  failed: '检查失败',
  stale: '结果已失效',
}
const statusIcons = {
  Pending: Minus,
  Running: LoaderCircle,
  Succeeded: Check,
  Failed: X,
  Skipped: Minus,
}

function statusClass(status: string) {
  return `is-${status.toLowerCase()}`
}

function statusIcon(status: keyof typeof statusIcons) {
  return statusIcons[status] || Minus
}
</script>

<template>
  <div class="service-build-precheck" :class="`is-${state}`">
    <div class="service-runtime-group__head">
      <div>
        <strong>镜像构建检查</strong>
        <span class="service-build-precheck__state" :class="`is-${state}`">
          {{ stateLabels[state] }}
        </span>
      </div>
      <button
        type="button"
        class="service-build-precheck__action"
        :disabled="disabled || state === 'running'"
        @click="emit('check')"
      >
        <span>{{ precheck ? '重新检查' : '开始构建检查' }}</span>
      </button>
    </div>

    <div v-if="precheck" class="service-build-precheck__groups">
      <div
        v-for="group in precheck.groups"
        :key="group.key"
        class="service-build-precheck__group"
      >
        <div class="service-build-precheck__group-title service-build-precheck__row">
          <span class="service-build-precheck__group-label">{{ groupLabels[group.key] || group.key }}</span>
          <span
            class="service-build-precheck__status service-build-precheck__status--group"
            :class="statusClass(displayGroupStatus(group))"
          >
            <component :is="statusIcon(displayGroupStatus(group))" />
            <span>{{ statusLabels[displayGroupStatus(group)] || displayGroupStatus(group) }}</span>
          </span>
        </div>
        <div
          v-for="item in group.items"
          :key="item.key"
          class="service-build-precheck__item service-build-precheck__row"
          :class="statusClass(item.status)"
        >
          <span>{{ itemLabels[item.key] || item.key }}</span>
          <span class="service-build-precheck__status" :class="statusClass(item.status)">
            <component :is="statusIcon(item.status)" />
            <span>{{ statusLabels[item.status] || item.status }}</span>
          </span>
          <small v-if="item.message" class="service-build-precheck__message">
            {{ item.message }}
          </small>
        </div>
      </div>
    </div>
  </div>
</template>
