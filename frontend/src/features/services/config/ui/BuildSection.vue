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
  }
}>()

const emit = defineEmits<{
  edit: []
  cancel: []
  save: []
}>()
</script>

<template>
  <div class="config-section">
    <div class="config-section-header">
      <h3 class="section-title">镜像构建</h3>
      <ElButton v-if="!editing" size="small" @click="emit('edit')">编辑</ElButton>
      <template v-else>
        <ElButton size="small" @click="emit('cancel')">取消</ElButton>
        <ElButton type="primary" size="small" :loading="saving" @click="emit('save')">保存</ElButton>
      </template>
    </div>
    <div v-if="!editing" class="config-grid">
      <div class="config-item">
        <span class="config-label">构建启用</span>
        <span class="config-value">{{ service.build_enabled ? '是' : '否' }}</span>
      </div>
      <div v-if="service.build_enabled" class="config-item">
        <span class="config-label">构建 Agent</span>
        <span class="config-value">{{ agents.find(a => a.device_id === service.build_agent_id)?.remark || service.build_agent_id }}</span>
      </div>
      <div v-if="service.build_enabled" class="config-item">
        <span class="config-label">代码仓库</span>
        <span class="config-value mono">{{ service.git_repository }}</span>
      </div>
      <div v-if="service.build_enabled" class="config-item">
        <span class="config-label">构建目录</span>
        <span class="config-value mono">{{ service.build_context_dir || '.' }}</span>
      </div>
      <div v-if="service.build_enabled" class="config-item">
        <span class="config-label">多平台构建</span>
        <span class="config-value">{{ service.multi_platform_build_enabled ? '是' : '否' }}</span>
      </div>
      <div v-if="service.build_enabled && service.multi_platform_build_enabled" class="config-item">
        <span class="config-label">构建平台</span>
        <span class="config-value mono">{{ service.build_platforms.join(', ') }}</span>
      </div>
      <div v-if="service.build_enabled" class="config-item">
        <span class="config-label">最长构建时间</span>
        <span class="config-value">{{ service.build_timeout_minutes }} 分钟</span>
      </div>
    </div>
    <div v-else>
      <div class="config-form-row">
        <span class="config-form-label">启用构建</span>
        <ElSwitch v-model="form.buildEnabled" />
      </div>
      <div v-if="form.buildEnabled" class="config-form-grid">
        <ElSelect v-model="form.buildAgentId" filterable placeholder="构建 Agent">
          <el-option v-for="agent in agents" :key="agent.device_id" :label="agent.remark || agent.device_id" :value="agent.device_id" />
        </ElSelect>
        <ElInput v-model="form.gitRepository" placeholder="Git 仓库，例如 git@example.com:team/app.git" />
        <ElInput v-model="form.buildContextDir" placeholder="构建工作目录，例如 . 或 services/api" />
        <div class="config-form-row">
          <span class="config-form-label">多平台构建</span>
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
      </div>
    </div>
  </div>
</template>
