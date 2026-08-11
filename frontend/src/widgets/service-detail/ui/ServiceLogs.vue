<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { Search, Delete, Download, FullScreen } from '@element-plus/icons-vue'
import { ElInput, ElButton } from 'element-plus'
import { UiSkeleton } from '@/shared/ui'

export interface LogEntry {
  line: number
  message: string
  coloredMessage: string
}

const props = defineProps<{
  logs: string
  loading: boolean
  initialLoading?: boolean
  fill?: boolean
}>()

const emit = defineEmits<{
  (e: 'refresh'): void
}>()

const searchQuery = ref('')
const showFullscreen = ref(false)

const ansiColorMap: Record<string, string> = {
  '30': '#000000',
  '31': '#ef4444',
  '32': '#10b981',
  '33': '#f59e0b',
  '34': '#3b82f6',
  '35': '#8b5cf6',
  '36': '#06b6d4',
  '37': '#ffffff',
}

function parseAnsi(text: string): string {
  let result = ''
  let i = 0
  while (i < text.length) {
    if (text[i] === '\x1b' && text[i + 1] === '[') {
      const match = text.slice(i).match(/^\x1b\[([0-9;]*?)m/)
      if (match) {
        const codes = match[1].split(';')
        if (codes.includes('0')) {
          result += '</span>'
        } else {
          const color = codes.find(c => ansiColorMap[c])
          if (color) {
            result += `<span style="color: ${ansiColorMap[color]}">`
          }
        }
        i += match[0].length
        continue
      }
    }
    result += text[i]
    i++
  }
  return result
}

function stripAnsi(text: string): string {
  return text.replace(/\x1b\[[0-9;]*m/g, '')
}

const parsedLogs = computed<LogEntry[]>(() => {
  if (!props.logs) return []
  const lines = props.logs.split('\n').filter(line => line.trim())
  return lines.map((line, index) => {
    const cleanLine = stripAnsi(line)
    return {
      line: index + 1,
      message: cleanLine,
      coloredMessage: parseAnsi(line),
    }
  })
})

const filteredLogs = computed(() => {
  let result = parsedLogs.value
  if (searchQuery.value) {
    const query = searchQuery.value.toLowerCase()
    result = result.filter(log => 
      log.message.toLowerCase().includes(query)
    )
  }
  return result
})

function handleClear() {
  searchQuery.value = ''
}

function handleDownload() {
  if (!props.logs) return
  const blob = new Blob([props.logs], { type: 'text/plain' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `service-logs-${new Date().toISOString().slice(0, 10)}.log`
  a.click()
  URL.revokeObjectURL(url)
}

function toggleFullscreen() {
  showFullscreen.value = !showFullscreen.value
}

watch(() => props.logs, () => {
  if (showFullscreen.value) {
    const container = document.querySelector('.logs-container') as HTMLElement
    if (container) container.scrollTop = container.scrollHeight
  }
})
</script>

<template>
  <div class="logs-wrapper" :class="{ fullscreen: showFullscreen, 'logs-wrapper--fill': props.fill }">
    <div class="logs-header">
      <div class="logs-title">日志</div>
      <div class="logs-toolbar">
        <div class="toolbar-left">
          <ElInput
            v-model="searchQuery"
            placeholder="搜索日志内容（支持正则）"
            size="small"
            :prefix-icon="Search"
            class="search-input rounded-full"
          />
        </div>
        <div class="toolbar-right">
          <ElButton :icon="Delete" size="small" class="rounded-full" @click="handleClear">清屏</ElButton>
          <ElButton :icon="Download" size="small" class="rounded-full" @click="handleDownload">下载日志</ElButton>
          <ElButton :icon="FullScreen" size="small" class="rounded-full" @click="toggleFullscreen">全屏查看</ElButton>
          <ElButton type="primary" size="small" class="rounded-full" :loading="loading" @click="emit('refresh')">刷新</ElButton>
        </div>
      </div>
    </div>

    <div class="logs-container" :aria-busy="initialLoading || undefined">
      <div v-if="initialLoading" class="logs-skeleton" aria-hidden="true">
        <div v-for="line in 10" :key="line"><UiSkeleton width="34px" /><UiSkeleton :width="`${48 + (line % 5) * 9}%`" /></div>
      </div>
      <div v-else-if="filteredLogs.length === 0" class="empty-logs">
        {{ logs ? '没有匹配的日志' : '暂无日志' }}
      </div>
      <div
        v-for="log in filteredLogs"
        :key="log.line"
        class="log-line"
      >
        <span class="log-line-number">{{ log.line }}</span>
        <span class="log-message" v-html="log.coloredMessage"></span>
      </div>
    </div>

    <button v-if="showFullscreen" class="exit-fullscreen" @click="toggleFullscreen">退出全屏</button>
  </div>
</template>

<style scoped>
.logs-wrapper {
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
.logs-skeleton { display: grid; gap: 9px; padding: 16px; --ui-bg-active: #e2e8f0; --ui-bg-hover: #f1f5f9; }
.logs-skeleton > div { display: grid; grid-template-columns: 42px minmax(0, 1fr); gap: 12px; align-items: center; }

.logs-wrapper--fill {
  flex: 1;
  min-height: 0;
  height: 100%;
}

.logs-wrapper.fullscreen {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 1000;
  border-radius: 0;
}

.logs-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  background: #f9fafb;
  border-bottom: 1px solid #e5e7eb;
  flex-wrap: wrap;
  gap: 12px;
}

.logs-title {
  font-size: 14px;
  font-weight: 600;
  color: #1f2937;
}

.logs-toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex: 1;
  min-width: 0;
}

.toolbar-left {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.toolbar-right {
  display: flex;
  gap: 8px;
}



.search-input {
  width: 200px;
}

.logs-container {
  flex: 1;
  min-height: 300px;
  max-height: 500px;
  overflow: auto;
  padding: 12px;
  background: #111827;
  font-family: var(--app-font-mono);
  font-size: 12px;
  line-height: 1.6;
}

.logs-wrapper--fill .logs-container {
  min-height: 0;
  max-height: none;
}

.empty-logs {
  text-align: center;
  padding: 40px;
  color: #6b7280;
}

.log-line {
  display: flex;
  gap: 12px;
  padding: 2px 0;
  white-space: pre-wrap;
  word-break: break-all;
}

.log-line-number {
  color: #6b7280;
  width: 40px;
  flex-shrink: 0;
  text-align: right;
}

.log-message {
  color: #d1d5db;
  flex: 1;
}

.exit-fullscreen {
  position: fixed;
  top: 16px;
  right: 16px;
  padding: 8px 16px;
  background: rgba(255, 255, 255, 0.9);
  border: 1px solid #e5e7eb;
  border-radius: 6px;
  font-size: 13px;
  cursor: pointer;
  z-index: 1001;
}

.exit-fullscreen:hover {
  background: #ffffff;
}

@media (max-width: 640px) {
  .logs-toolbar {
    flex-direction: column;
    align-items: stretch;
  }

  .toolbar-left,
  .toolbar-right {
    justify-content: center;
  }

  .search-input {
    width: 100%;
  }
}
</style>
