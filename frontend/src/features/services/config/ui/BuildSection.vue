<script setup lang="ts">
import { ElButton, ElCheckbox, ElCheckboxGroup, ElInput, ElInputNumber, ElSelect, ElSwitch } from 'element-plus'
import type { DockerService } from '@/entities/service'
import type { AgentInfo } from '@/entities/agent'
import type { BuildPlatform } from '@/entities/service'

defineProps<{
  service: DockerService
  agents: AgentInfo[]
  editing: boolean
  saving: boolean
  form: {
    buildEnabled: boolean
    buildAgentId: string
    gitRepository: string
    buildContextDir: string
    multiPlatformBuildEnabled: boolean
    buildPlatforms: BuildPlatform[]
    buildTimeoutMinutes: number
    githubWebhookEnabled: boolean
    githubWebhookSecret: string
  }
}>()

const emit = defineEmits<{
  edit: []
  cancel: []
  save: []
}>()
</script>

<template>
  <div class="rounded-lg border border-slate-200 bg-white p-5">
    <div class="mb-4 flex items-center justify-between gap-3">
      <h3 class="section-title">镜像构建</h3>
      <ElButton v-if="!editing" size="small" @click="emit('edit')">编辑</ElButton>
      <template v-else>
        <ElButton size="small" @click="emit('cancel')">取消</ElButton>
        <ElButton type="primary" size="small" :loading="saving" @click="emit('save')">保存</ElButton>
      </template>
    </div>
    <div v-if="!editing" class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <div class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">构建启用</span>
        <span class="text-[13px] text-slate-800">{{ service.build_enabled ? '是' : '否' }}</span>
      </div>
      <div v-if="service.build_enabled" class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">构建 Agent</span>
        <span class="text-[13px] text-slate-800">{{ agents.find(a => a.device_id === service.build_agent_id)?.remark || service.build_agent_id }}</span>
      </div>
      <div v-if="service.build_enabled" class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">代码仓库</span>
        <span class="font-mono text-[13px] text-slate-800">{{ service.git_repository }}</span>
      </div>
      <div v-if="service.build_enabled" class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">构建目录</span>
        <span class="font-mono text-[13px] text-slate-800">{{ service.build_context_dir || '.' }}</span>
      </div>
      <div v-if="service.build_enabled" class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">多平台构建</span>
        <span class="text-[13px] text-slate-800">{{ service.multi_platform_build_enabled ? '是' : '否' }}</span>
      </div>
      <div v-if="service.build_enabled && service.multi_platform_build_enabled" class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">构建平台</span>
        <span class="font-mono text-[13px] text-slate-800">{{ service.build_platforms.join(', ') }}</span>
      </div>
      <div v-if="service.build_enabled" class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">最长构建时间</span>
        <span class="text-[13px] text-slate-800">{{ service.build_timeout_minutes }} 分钟</span>
      </div>
      <div v-if="service.build_enabled" class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">GitHub webhook</span>
        <span class="text-[13px] text-slate-800">{{ service.github_webhook_enabled ? '已启用' : '未启用' }}</span>
      </div>
      <div v-if="service.build_enabled && service.github_webhook_enabled" class="flex min-w-0 flex-col gap-1 rounded-lg bg-slate-50 p-3">
        <span class="text-xs text-slate-500">Webhook URL</span>
        <span class="font-mono text-[13px] text-slate-800">/api/webhooks/github</span>
      </div>
    </div>
    <div v-else>
      <div class="mb-4 flex items-center gap-3">
        <span class="text-sm text-slate-500">启用构建</span>
        <ElSwitch v-model="form.buildEnabled" />
      </div>
      <div v-if="form.buildEnabled" class="grid grid-cols-1 gap-3 md:grid-cols-2">
        <ElSelect v-model="form.buildAgentId" filterable placeholder="构建 Agent">
          <el-option v-for="agent in agents" :key="agent.device_id" :label="agent.remark || agent.device_id" :value="agent.device_id" />
        </ElSelect>
        <ElInput v-model="form.gitRepository" placeholder="Git 仓库，例如 git@example.com:team/app.git" />
        <ElInput v-model="form.buildContextDir" placeholder="构建工作目录，例如 . 或 services/api" />
        <div class="mb-4 flex items-center gap-3">
          <span class="text-sm text-slate-500">多平台构建</span>
          <ElSwitch v-model="form.multiPlatformBuildEnabled" />
        </div>
        <ElCheckboxGroup v-if="form.multiPlatformBuildEnabled" v-model="form.buildPlatforms">
          <ElCheckbox value="linux/amd64">linux/amd64</ElCheckbox>
          <ElCheckbox value="linux/arm64">linux/arm64</ElCheckbox>
        </ElCheckboxGroup>
        <ElInputNumber
          v-model="form.buildTimeoutMinutes"
          :min="1"
          :max="60"
          :step="1"
        />
        <div class="mb-4 flex items-center gap-3">
          <span class="text-sm text-slate-500">GitHub webhook</span>
          <ElSwitch v-model="form.githubWebhookEnabled" />
        </div>
        <ElInput
          v-if="form.githubWebhookEnabled"
          v-model="form.githubWebhookSecret"
          type="password"
          show-password
          placeholder="GitHub webhook secret"
        />
      </div>
    </div>
  </div>
</template>
