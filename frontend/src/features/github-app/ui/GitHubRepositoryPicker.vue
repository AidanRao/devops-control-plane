<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ElButton, ElOption, ElSelect } from 'element-plus'
import { notify } from '@/shared/lib/uiFeedback'
import {
  fetchGitHubInstallations,
  fetchGitHubInstallUrl,
  fetchGitHubRepositories,
  type GitHubInstallation,
  type GitHubRepository,
} from '../api/githubAppApi'

const props = defineProps<{
  installationId: number
  repositoryId: number
  disabled?: boolean
}>()

const emit = defineEmits<{
  (event: 'update:installationId', value: number): void
  (event: 'update:repositoryId', value: number): void
  (event: 'update:repositoryFullName', value: string): void
  (event: 'repository-selected', value: GitHubRepository): void
}>()

const installations = ref<GitHubInstallation[]>([])
const repositories = ref<GitHubRepository[]>([])
const loadingInstallations = ref(false)
const loadingRepositories = ref(false)
const installing = ref(false)

async function loadInstallations(preferredId = props.installationId) {
  loadingInstallations.value = true
  try {
    installations.value = await fetchGitHubInstallations()
    const selected = installations.value.find((item) => item.id === preferredId)
    if (selected) emit('update:installationId', selected.id)
  } catch (error: any) {
    notify.error(error?.response?.data?.detail || '加载 GitHub App installation 失败')
  } finally {
    loadingInstallations.value = false
  }
}

async function loadRepositories(installationId: number) {
  repositories.value = []
  if (!installationId) return
  loadingRepositories.value = true
  try {
    repositories.value = await fetchGitHubRepositories(installationId)
  } catch (error: any) {
    notify.error(error?.response?.data?.detail || '加载 GitHub 仓库失败')
  } finally {
    loadingRepositories.value = false
  }
}

function selectInstallation(value: number) {
  emit('update:installationId', value)
  emit('update:repositoryId', 0)
  emit('update:repositoryFullName', '')
}

function selectRepository(value: number) {
  emit('update:repositoryId', value)
  const repository = repositories.value.find((item) => item.id === value)
  emit('update:repositoryFullName', repository?.full_name || '')
  if (repository) emit('repository-selected', repository)
}

async function installApp() {
  installing.value = true
  try {
    const url = await fetchGitHubInstallUrl()
    const popup = window.open(url, 'github-app-install', 'popup=yes,width=1040,height=760')
    if (!popup) notify.warning('浏览器阻止了安装窗口，请允许本站打开弹窗')
  } catch (error: any) {
    notify.error(error?.response?.data?.detail || '无法打开 GitHub App 安装页面')
  } finally {
    installing.value = false
  }
}

async function handleInstallMessage(event: MessageEvent) {
  if (event.origin !== window.location.origin) return
  if (event.data?.type !== 'devops-control-plane:github-app-installed') return
  const installationId = Number(event.data.installationId) || 0
  await loadInstallations(installationId)
  if (installationId) {
    emit('update:installationId', installationId)
    emit('update:repositoryId', 0)
    emit('update:repositoryFullName', '')
    await loadRepositories(installationId)
  }
  notify.success('GitHub App 安装完成，请选择仓库')
}

watch(() => props.installationId, loadRepositories, { immediate: true })
onMounted(() => {
  window.addEventListener('message', handleInstallMessage)
  void loadInstallations()
})
onBeforeUnmount(() => window.removeEventListener('message', handleInstallMessage))
</script>

<template>
  <div class="github-repository-picker">
    <div class="github-repository-picker__install">
      <ElSelect
        :model-value="installationId || undefined"
        :loading="loadingInstallations"
        :disabled="disabled"
        filterable
        placeholder="选择 GitHub 账号或组织"
        @update:model-value="selectInstallation"
      >
        <ElOption
          v-for="installation in installations"
          :key="installation.id"
          :label="installation.account_login"
          :value="installation.id"
        />
      </ElSelect>
      <ElButton :loading="installing" :disabled="disabled" @click="installApp">
        安装 GitHub App
      </ElButton>
    </div>
    <ElSelect
      :model-value="repositoryId || undefined"
      :loading="loadingRepositories"
      :disabled="disabled || !installationId"
      filterable
      placeholder="选择已授权仓库"
      @update:model-value="selectRepository"
    >
      <ElOption
        v-for="repository in repositories"
        :key="repository.id"
        :label="repository.full_name"
        :value="repository.id"
      />
    </ElSelect>
  </div>
</template>

<style scoped>
.github-repository-picker { display: grid; gap: 12px; width: 100%; }
.github-repository-picker__install { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 10px; }
@media (max-width: 640px) { .github-repository-picker__install { grid-template-columns: 1fr; } }
</style>
