<script setup lang="ts">
import { ElButton, ElCheckbox, ElCheckboxGroup, ElInput, ElInputNumber, ElSelect, ElSwitch } from 'element-plus'
import type { DockerService } from '@/entities/service'
import type { AgentInfo } from '@/entities/agent'
import type { BuildPlatform } from '@/entities/service'
import { GitHubRepositoryPicker } from '@/features/github-app'
import SettingsCard from './SettingsCard.vue'
import SettingsField from './SettingsField.vue'
import SettingsFormField from './SettingsFormField.vue'

defineProps<{
  service: DockerService
  agents: AgentInfo[]
  editing: boolean
  saving: boolean
  form: {
    buildEnabled: boolean
    buildAgentId: string
    githubInstallationId: number
    githubRepositoryId: number
    githubRepositoryFullName: string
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
  <SettingsCard
    title="镜像构建"
    description="连接代码仓库，选择构建 Agent，并配置工作目录、目标平台与超时时间。"
    footer-text="构建配置用于生成可发布的服务镜像"
    :editing="editing"
    :saving="saving"
    @edit="emit('edit')"
    @cancel="emit('cancel')"
    @save="emit('save')"
  >
    <div v-if="!editing" class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <SettingsField label="构建启用" :value="service.build_enabled ? '是' : '否'" wide />
      <template v-if="service.build_enabled">
        <SettingsField label="构建 Agent" :value="agents.find(a => a.device_id === service.build_agent_id)?.remark || service.build_agent_id" />
        <SettingsField label="代码仓库" :value="service.github_repository_full_name" mono />
        <SettingsField label="构建目录" :value="service.build_context_dir || '.'" mono />
        <SettingsField label="多平台构建" :value="service.multi_platform_build_enabled ? '是' : '否'" />
        <SettingsField v-if="service.multi_platform_build_enabled" label="构建平台" :value="service.build_platforms.join(', ')" mono />
        <SettingsField label="最长构建时间" :value="`${service.build_timeout_minutes} 分钟`" />
        <SettingsField label="GitHub App installation" :value="service.github_installation_id" mono />
        <SettingsField label="Webhook URL" value="/api/github/webhook" mono />
      </template>
    </div>
    <div v-else class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <SettingsFormField label="启用构建" wide>
        <ElSwitch v-model="form.buildEnabled" />
      </SettingsFormField>
      <template v-if="form.buildEnabled">
        <SettingsFormField label="构建 Agent">
          <ElSelect v-model="form.buildAgentId" filterable placeholder="选择构建 Agent">
            <el-option v-for="agent in agents" :key="agent.device_id" :label="agent.remark || agent.device_id" :value="agent.device_id" />
          </ElSelect>
        </SettingsFormField>
        <SettingsFormField label="GitHub 仓库">
          <GitHubRepositoryPicker
            v-model:installation-id="form.githubInstallationId"
            v-model:repository-id="form.githubRepositoryId"
            v-model:repository-full-name="form.githubRepositoryFullName"
          />
        </SettingsFormField>
        <SettingsFormField label="构建工作目录">
          <ElInput v-model="form.buildContextDir" placeholder="例如 . 或 services/api" />
        </SettingsFormField>
        <SettingsFormField label="多平台构建">
          <ElSwitch v-model="form.multiPlatformBuildEnabled" />
        </SettingsFormField>
        <SettingsFormField v-if="form.multiPlatformBuildEnabled" label="构建平台" wide>
          <ElCheckboxGroup v-model="form.buildPlatforms">
            <ElCheckbox value="linux/amd64">linux/amd64</ElCheckbox>
            <ElCheckbox value="linux/arm64">linux/arm64</ElCheckbox>
          </ElCheckboxGroup>
        </SettingsFormField>
        <SettingsFormField label="最长构建时间（分钟）">
          <ElInputNumber v-model="form.buildTimeoutMinutes" :min="1" :max="60" :step="1" />
        </SettingsFormField>
      </template>
    </div>
    <template #actions>
      <ElButton v-if="editing && form.buildEnabled" size="small" text disabled>Webhook 自动配置</ElButton>
    </template>
  </SettingsCard>
</template>
