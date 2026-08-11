<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElOption } from 'element-plus'
import {
  AlertOctagon,
  Box,
  CheckCircle2,
  ExternalLink,
  GitBranch,
  GitCommitHorizontal,
  Info,
  LoaderCircle,
} from 'lucide-vue-next'
import {
  createDeploymentRequest,
  fetchDeploymentCreationOptions,
  resolveDeploymentCodeReference,
  type DeploymentCreationOptions,
  type ResolvedDeploymentCodeReference,
} from '@/entities/deployment'
import { getErrorMessage } from '@/shared/lib/errors'
import { githubBranchUrl, githubCommitUrl } from '@/shared/lib/githubLinks'
import { formatDateTime } from '@/shared/lib/time'
import { notify } from '@/shared/lib/uiFeedback'
import {
  UiButton,
  UiEnvironmentBadge,
  UiInput,
  UiModal,
  UiSelect,
  UiSkeleton,
} from '@/shared/ui'

const props = defineProps<{
  open: boolean
  projectId: string
  serviceId: string
  currentEnvironment: string
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
}>()

const router = useRouter()
const options = ref<DeploymentCreationOptions | null>(null)
const optionsLoading = ref(false)
const optionsError = ref('')
const sourceMode = ref<'git' | 'image'>('git')
const reference = ref('')
const resolvedReference = ref<ResolvedDeploymentCodeReference | null>(null)
const resolving = ref(false)
const resolveError = ref('')
const gitEnvironment = ref('')
const imageEnvironment = ref('')
const imageTag = ref('')
const submitting = ref(false)
const submitError = ref('')
let resolveTimer: number | undefined
let resolveVersion = 0
let resolveSelectedBranchImmediately = false

const gitEnabled = computed(() => options.value?.git.enabled === true)
const activeEnvironment = computed(() =>
  sourceMode.value === 'git' ? gitEnvironment.value : imageEnvironment.value,
)
const confirmText = computed(() =>
  activeEnvironment.value
    ? `Create ${activeEnvironment.value} Deployment`
    : 'Create Deployment',
)
const canSubmit = computed(() => {
  if (submitting.value || optionsLoading.value || optionsError.value) return false
  if (sourceMode.value === 'git') {
    return Boolean(resolvedReference.value && gitEnvironment.value)
  }
  return Boolean(imageTag.value.trim() && imageEnvironment.value)
})
const environmentOptions = computed(() =>
  (options.value?.environments ?? []).map(name => ({ label: name, value: name })),
)
const gitEnvironmentOptions = computed(() =>
  (resolvedReference.value?.environment.candidates ?? [])
    .map(name => ({ label: name, value: name })),
)
const suggestedTags = computed(() => (options.value?.image.tags ?? []).slice(0, 3))
const repositoryPlaceholder = computed(() => {
  const repository = options.value?.git.repository_full_name
  return repository ? `https://github.com/${repository}/tree/main` : 'Branch, commit, or GitHub URL'
})

const sourceBranchUrl = computed(() => {
  const ref = resolvedReference.value
  if (!ref || ref.source.type !== 'branch' || !ref.source.branch) return ''
  return githubBranchUrl(options.value?.git.repository_full_name ?? '', ref.source.branch)
})
const sourceCommitUrl = computed(() => {
  const ref = resolvedReference.value
  if (!ref || !ref.source.commit_sha) return ''
  return githubCommitUrl(options.value?.git.repository_full_name ?? '', ref.source.commit_sha)
})

function tagCreatedAt(value?: string | null) {
  return value ? formatDateTime(value) : '—'
}

function connectedLabel(value?: string | null) {
  if (!value) return 'Connected date unavailable'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Connected date unavailable'
  return `Connected ${new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  }).format(date)}`
}

function resetState() {
  if (resolveTimer !== undefined) window.clearTimeout(resolveTimer)
  resolveVersion += 1
  options.value = null
  optionsError.value = ''
  reference.value = ''
  resolvedReference.value = null
  resolveError.value = ''
  gitEnvironment.value = ''
  imageEnvironment.value = ''
  imageTag.value = ''
  submitError.value = ''
  sourceMode.value = 'git'
}

async function loadOptions() {
  optionsLoading.value = true
  optionsError.value = ''
  try {
    options.value = await fetchDeploymentCreationOptions(props.projectId, props.serviceId)
    sourceMode.value = options.value.git.enabled ? 'git' : 'image'
    imageEnvironment.value = options.value.environments.includes(props.currentEnvironment)
      ? props.currentEnvironment
      : options.value.environments.find(name => name === 'production')
        ?? options.value.environments[0]
        ?? ''
  } catch (error) {
    optionsError.value = getErrorMessage(error, 'Failed to load deployment options')
  } finally {
    optionsLoading.value = false
  }
}

async function resolveReference(value = reference.value) {
  const cleanReference = value.trim()
  const version = ++resolveVersion
  if (!cleanReference || !gitEnabled.value || sourceMode.value !== 'git') {
    resolving.value = false
    resolvedReference.value = null
    resolveError.value = ''
    gitEnvironment.value = ''
    return
  }
  resolving.value = true
  resolvedReference.value = null
  resolveError.value = ''
  gitEnvironment.value = ''
  submitError.value = ''
  try {
    const result = await resolveDeploymentCodeReference(
      props.projectId,
      props.serviceId,
      cleanReference,
    )
    if (version !== resolveVersion) return
    resolvedReference.value = result
    gitEnvironment.value = result.environment.selected ?? ''
  } catch (error) {
    if (version !== resolveVersion) return
    resolveError.value = getErrorMessage(error, 'Failed to resolve the Git reference')
  } finally {
    if (version === resolveVersion) resolving.value = false
  }
}

function scheduleResolve() {
  if (resolveTimer !== undefined) window.clearTimeout(resolveTimer)
  resolveTimer = window.setTimeout(() => void resolveReference(), 450)
}

function selectSuggestedBranch(branch: string) {
  if (resolveTimer !== undefined) window.clearTimeout(resolveTimer)
  resolveSelectedBranchImmediately = true
  reference.value = branch
  void resolveReference(branch)
}

function selectSuggestedTag(tag: string) {
  imageTag.value = tag
  submitError.value = ''
}

async function submit() {
  if (!canSubmit.value) return
  submitting.value = true
  submitError.value = ''
  try {
    const result = sourceMode.value === 'git' && resolvedReference.value
      ? await createDeploymentRequest(
          props.projectId,
          props.serviceId,
          {
            type: 'git',
            reference_type: resolvedReference.value.source.type,
            branch: resolvedReference.value.source.branch,
            commit_sha: resolvedReference.value.source.commit_sha,
          },
          gitEnvironment.value,
        )
      : await createDeploymentRequest(
          props.projectId,
          props.serviceId,
          { type: 'image', image_tag: imageTag.value.trim() },
          imageEnvironment.value,
        )
    emit('update:open', false)
    notify.success('Deployment created')
    await router.push({
      name: 'delivery-detail',
      params: { deliveryTargetId: result.id },
    })
  } catch (error) {
    submitError.value = getErrorMessage(error, 'Failed to create deployment')
  } finally {
    submitting.value = false
  }
}

watch(() => props.open, (open) => {
  if (!open) return
  resetState()
  void loadOptions()
})
watch(reference, () => {
  resolvedReference.value = null
  resolveError.value = ''
  gitEnvironment.value = ''
  if (resolveSelectedBranchImmediately) {
    resolveSelectedBranchImmediately = false
    return
  }
  scheduleResolve()
})
watch(sourceMode, () => {
  submitError.value = ''
  if (sourceMode.value === 'git' && reference.value.trim() && !resolvedReference.value) {
    scheduleResolve()
  }
})
</script>

<template>
  <UiModal
    :open="open"
    title="Create Deployment"
    size="lg"
    :busy="submitting"
    @update:open="emit('update:open', $event)"
  >
    <div class="deployment-modal">
      <div class="source-switch" aria-label="Deployment source">
        <button
          type="button"
          :class="{ active: sourceMode === 'git' }"
          :disabled="submitting || !gitEnabled"
          @click="sourceMode = 'git'"
        >
          <GitBranch :size="16" />
          <span>Git Repository</span>
        </button>
        <button
          type="button"
          :class="{ active: sourceMode === 'image' }"
          :disabled="submitting"
          @click="sourceMode = 'image'"
        >
          <Box :size="16" />
          <span>Container Image</span>
        </button>
      </div>

      <div v-if="optionsLoading" class="deployment-options-skeleton" aria-busy="true" aria-label="Loading deployment options">
        <div class="repository-card" aria-hidden="true"><UiSkeleton variant="circle" width="38px" height="38px" /><div><UiSkeleton width="190px" /><UiSkeleton width="130px" /></div></div>
        <UiSkeleton width="72%" />
        <div class="deployment-options-skeleton__field"><UiSkeleton width="140px" /><UiSkeleton variant="rect" height="36px" /></div>
        <div class="deployment-options-skeleton__field"><UiSkeleton width="104px" /><UiSkeleton variant="rect" height="36px" /></div>
        <div class="deployment-options-skeleton__chips"><UiSkeleton v-for="chip in 3" :key="chip" variant="rect" width="92px" height="28px" /></div>
      </div>
      <div v-else-if="optionsError" class="inline-alert inline-alert--error">
        <AlertOctagon :size="19" />
        <span>{{ optionsError }}</span>
      </div>

      <template v-else-if="options">
        <section v-if="sourceMode === 'git'" class="source-panel">
          <div class="repository-card">
            <svg class="github-icon" viewBox="0 0 14 14" width="38" height="38" fill="currentColor" aria-label="github">
              <path d="M7 .175c-3.872 0-7 3.128-7 7 0 3.084 2.013 5.71 4.79 6.65.35.066.482-.153.482-.328v-1.181c-1.947.415-2.363-.941-2.363-.941-.328-.81-.787-1.028-.787-1.028-.634-.438.044-.416.044-.416.7.044 1.071.722 1.071.722.635 1.072 1.641.766 2.035.59.066-.459.24-.765.437-.94-1.553-.175-3.193-.787-3.193-3.456 0-.766.262-1.378.721-1.881-.065-.175-.306-.897.066-1.86 0 0 .59-.197 1.925.722a6.754 6.754 0 0 1 1.75-.24c.59 0 1.203.087 1.75.24 1.335-.897 1.925-.722 1.925-.722.372.963.131 1.685.066 1.86.46.48.722 1.115.722 1.88 0 2.691-1.641 3.282-3.194 3.457.24.219.481.634.481 1.29v1.926c0 .197.131.415.481.328C11.988 12.884 14 10.259 14 7.175c0-3.872-3.128-7-7-7z" fill-rule="nonzero" />
            </svg>
            <div>
              <a
                :href="options.git.repository_url"
                target="_blank"
                rel="noreferrer"
              >
                {{ options.git.repository_full_name }}
                <ExternalLink :size="15" />
              </a>
              <span>{{ connectedLabel(options.git.connected_at) }}</span>
            </div>
          </div>

          <p class="source-help">
            Paste a branch, commit, or URL to create a deployment from your code.
          </p>

          <label class="field-label" for="deployment-reference">Branch, Commit, or URL</label>
          <UiInput
            id="deployment-reference"
            v-model="reference"
            :placeholder="repositoryPlaceholder"
            :disabled="submitting"
            clearable
            @keyup.enter="resolveReference()"
          >
            <template #suffix>
              <LoaderCircle v-if="resolving" class="spin status-icon" :size="18" />
              <CheckCircle2
                v-else-if="resolvedReference"
                class="status-icon status-icon--success"
                :size="18"
              />
              <AlertOctagon
                v-else-if="resolveError"
                class="status-icon status-icon--error"
                :size="18"
              />
            </template>
          </UiInput>

          <div v-if="resolveError" class="inline-alert inline-alert--error">
            <AlertOctagon :size="19" />
            <span>{{ resolveError }}</span>
          </div>

          <div v-if="resolvedReference" class="resolved-card">
            <div class="resolved-row resolved-row--source">
              <GitBranch v-if="resolvedReference.source.type === 'branch'" :size="19" />
              <GitCommitHorizontal v-else :size="19" />
              <a
                v-if="sourceBranchUrl"
                :href="sourceBranchUrl"
                class="source-link"
                target="_blank"
                rel="noreferrer"
              >
                <strong>{{ resolvedReference.source.branch }}</strong>
                <ExternalLink :size="15" />
              </a>
              <strong v-else>Detached commit</strong>
              <UiEnvironmentBadge
                v-if="resolvedReference.environment.mode === 'resolved' && gitEnvironment"
                :name="gitEnvironment"
              />
              <UiSelect
                v-else
                v-model="gitEnvironment"
                class="environment-select"
                :options="gitEnvironmentOptions"
                placeholder="Select environment"
                :disabled="submitting"
                filterable
              />
            </div>
            <div class="resolved-row">
              <GitCommitHorizontal :size="18" />
              <a
                :href="sourceCommitUrl"
                class="source-link"
                target="_blank"
                rel="noreferrer"
              >
                <code :title="resolvedReference.source.commit_sha">
                  {{ resolvedReference.source.short_commit }}
                </code>
                <ExternalLink :size="15" />
              </a>
              <span>{{ resolvedReference.source.message || 'No commit message' }}</span>
            </div>
          </div>

          <div v-if="options.git.suggested_branches.length && !reference.trim()" class="suggestions">
            <button
              v-for="branch in options.git.suggested_branches"
              :key="branch"
              type="button"
              :disabled="submitting"
              @click="selectSuggestedBranch(branch)"
            >
              <GitBranch :size="16" />
              <code>{{ branch }}</code>
            </button>
          </div>
        </section>

        <section v-else class="source-panel">
          <p class="source-help">
            Deploy directly from an existing image in the repository connected to this service.
          </p>

          <div class="image-repository">
            <span class="field-label">Image repository</span>
            <div><Box :size="18" /><code>{{ options.image.repository }}</code></div>
          </div>

          <div class="image-fields">
            <div>
              <label class="field-label">Tag</label>
              <UiSelect
                v-model="imageTag"
                placeholder="Select or enter a tag"
                :disabled="submitting"
                filterable
                allow-create
                default-first-option
              >
                <ElOption
                  v-for="item in options.image.tags"
                  :key="item.tag"
                  :label="item.tag"
                  :value="item.tag"
                >
                  <span class="tag-option">
                    <code>{{ item.tag }}</code>
                    <span>{{ tagCreatedAt(item.created_at) }}</span>
                  </span>
                </ElOption>
              </UiSelect>
            </div>
            <div>
              <label class="field-label">Environment</label>
              <UiSelect
                v-model="imageEnvironment"
                :options="environmentOptions"
                placeholder="Select environment"
                :disabled="submitting"
                filterable
              />
            </div>
          </div>

          <div v-if="suggestedTags.length && !imageTag.trim()" class="suggestions">
            <button
              v-for="item in suggestedTags"
              :key="item.tag"
              type="button"
              :disabled="submitting"
              @click="selectSuggestedTag(item.tag)"
            >
              <Box :size="15" />
              <code>{{ item.tag }}</code>
              <span class="suggestion-time">{{ tagCreatedAt(item.created_at) }}</span>
            </button>
          </div>
        </section>

        <div v-if="submitError" class="inline-alert inline-alert--error">
          <AlertOctagon :size="19" />
          <span>{{ submitError }}</span>
        </div>
        <div
          v-else-if="sourceMode === 'git' && resolvedReference?.source.type === 'commit'"
          class="inline-alert"
        >
          <Info :size="19" />
          <span>A detached commit has no canonical branch. Select the environment to deploy it to.</span>
        </div>
      </template>
    </div>

    <template #footer>
      <div class="deployment-footer">
        <UiButton :disabled="submitting" @click="emit('update:open', false)">Cancel</UiButton>
        <UiButton
          variant="primary"
          :loading="submitting"
          :disabled="!canSubmit"
          @click="submit"
        >
          {{ confirmText }}
        </UiButton>
      </div>
    </template>
  </UiModal>
</template>

<style scoped>
.deployment-modal,
.source-panel {
  display: grid;
  gap: 20px;
}

.source-switch {
  display: grid;
  grid-template-columns: 1fr 1fr;
  padding: 3px;
  border: 1px solid #e4e4e7;
  border-radius: 10px;
  background: #f4f4f5;
}

.source-switch button {
  min-height: 38px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 9px;
  border: 0;
  border-radius: 7px;
  color: #71717a;
  background: transparent;
  font: inherit;
  font-size: 13px;
  cursor: pointer;
}

.source-switch button.active {
  color: #18181b;
  background: #fff;
  box-shadow: 0 1px 3px rgb(0 0 0 / 10%);
  font-weight: 600;
}

.source-switch button:disabled {
  cursor: not-allowed;
  opacity: .48;
}

.repository-card {
  display: flex;
  align-items: center;
  gap: 14px;
  padding-top: 4px;
  color: #18181b;
}

.repository-card > div {
  min-width: 0;
  display: grid;
  gap: 4px;
}

.repository-card a {
  min-width: 0;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: #18181b;
  font-size: 16px;
  font-weight: 600;
  text-decoration: none;
}

.repository-card a:hover { text-decoration: underline; }
.repository-card span,
.source-help { color: #71717a; font-size: 13px; }
.source-help { margin: 0; line-height: 1.65; }
.field-label { color: #3f3f46; font-size: 13px; font-weight: 600; }

.resolved-card,
.image-repository {
  display: grid;
  gap: 11px;
  padding: 14px;
  border: 1px solid #e4e4e7;
  border-radius: 10px;
}

.resolved-row {
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 9px;
  color: #52525b;
  font-size: 13px;
}

.resolved-row--source { color: #27272a; }
.resolved-row--source strong {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.resolved-row--source :deep(.ui-environment-badge) { margin-left: auto; }
.environment-select { width: min(240px, 48%); margin-left: auto; }
.resolved-row code { color: #27272a; font-weight: 600; }
.resolved-row > span {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.suggestions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.suggestions button {
  min-height: 34px;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 6px 11px;
  border: 1px solid #e4e4e7;
  border-radius: 999px;
  color: #3f3f46;
  background: #fff;
  cursor: pointer;
}

.suggestions button:hover { border-color: #a1a1aa; background: #fafafa; }
.suggestions button:disabled { cursor: not-allowed; opacity: .55; }
.suggestion-time {
  margin-left: 4px;
  color: #a1a1aa;
  font-size: 11px;
}

.tag-option {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
}

.tag-option > span {
  color: #a1a1aa;
  font-size: 12px;
}

.image-repository > div {
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 9px;
}

.image-repository code {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
}

.github-icon { flex: 0 0 auto; }

.source-link {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  color: inherit;
  text-decoration: none;
}

.source-link:hover { text-decoration: underline; }
.source-link svg { flex: 0 0 auto; }

.image-fields {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(180px, .55fr);
  gap: 14px;
}

.image-fields > div { display: grid; gap: 8px; }

.inline-alert {
  min-height: 48px;
  display: flex;
  align-items: flex-start;
  gap: 10px;
  box-sizing: border-box;
  padding: 13px 14px;
  border-radius: 9px;
  color: #52525b;
  background: #f4f4f5;
  font-size: 13px;
  line-height: 1.55;
}
.deployment-options-skeleton { display: grid; gap: 18px; min-height: 310px; align-content: start; }
.deployment-options-skeleton__field { display: grid; gap: 8px; }
.deployment-options-skeleton__chips { display: flex; flex-wrap: wrap; gap: 8px; }

.inline-alert--error {
  color: #b91c1c;
  background: #fef2f2;
  border: 1px solid #fecaca;
}

.inline-alert svg { flex: 0 0 auto; margin-top: 1px; }
.status-icon--success { color: #2563eb; }
.status-icon--error { color: #dc2626; }
.spin { animation: spin 1s linear infinite; }
.deployment-footer { width: 100%; display: flex; justify-content: space-between; gap: 10px; }

@keyframes spin { to { transform: rotate(360deg); } }

@media (max-width: 620px) {
  .source-switch { grid-template-columns: 1fr; }
  .image-fields { grid-template-columns: 1fr; }
  .resolved-row--source { align-items: flex-start; flex-wrap: wrap; }
  .environment-select { width: 100%; margin-left: 28px; }
  .deployment-footer { align-items: stretch; flex-direction: column-reverse; }
  .deployment-footer :deep(button) { width: 100%; }
}
</style>
