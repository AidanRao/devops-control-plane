<script setup lang="ts">
import { ElInput } from 'element-plus'
import type { DockerService } from '@/entities/service'
import { GitHubRepositoryPicker } from '@/features/github-app'
import type { ServiceDefinitionForm } from '../model/serviceConfigForm'
import SettingsCard from './SettingsCard.vue'
import SettingsField from './SettingsField.vue'
import SettingsFormField from './SettingsFormField.vue'

defineProps<{
  service: DockerService
  editing: boolean
  saving: boolean
  form: ServiceDefinitionForm
}>()

const emit = defineEmits<{
  edit: []
  cancel: []
  save: []
}>()
</script>

<template>
  <SettingsCard
    title="Git Repository"
    description="通过 GitHub App 选择代码仓库，并设置自动构建使用的默认分支。"
    footer-text="仓库访问凭据由 GitHub App 在构建时签发"
    :editing="editing"
    :saving="saving"
    @edit="emit('edit')"
    @cancel="emit('cancel')"
    @save="emit('save')"
  >
    <div v-if="!editing" class="git-repository-grid">
      <SettingsField label="GitHub 仓库" :value="service.build.github_repository_full_name" mono />
      <SettingsField label="默认构建分支" :value="service.build.default_git_branch" mono />
    </div>
    <div v-else class="git-repository-grid">
      <SettingsFormField label="GitHub 仓库" wide>
        <GitHubRepositoryPicker
          v-model:installation-id="form.githubInstallationId"
          v-model:repository-id="form.githubRepositoryId"
          v-model:repository-full-name="form.githubRepositoryFullName"
          :disabled="saving"
          @repository-selected="form.defaultGitBranch = $event.default_branch"
        />
      </SettingsFormField>
      <SettingsFormField
        label="默认构建分支"
        hint="GitHub App 收到该分支的 push 事件时触发自动构建。"
        wide
      >
        <ElInput v-model="form.defaultGitBranch" placeholder="main" />
      </SettingsFormField>
    </div>
  </SettingsCard>
</template>

<style scoped>
.git-repository-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

@media (max-width: 640px) {
  .git-repository-grid {
    grid-template-columns: 1fr;
  }
}
</style>
