<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  Clock3,
  GitBranch,
  GitCommitHorizontal,
  RotateCcw,
} from 'lucide-vue-next'
import {
  fetchRollbackPreview,
  rollbackDeliveryRecord,
  type DeliveryRecord,
  type RollbackConfigStrategy,
  type RollbackPreview,
  type RollbackReleaseSummary,
} from '@/entities/delivery'
import { getErrorMessage } from '@/shared/lib/errors'
import { shortCommitSha } from '@/shared/lib/githubLinks'
import { formatDateTime } from '@/shared/lib/time'
import { notify } from '@/shared/lib/uiFeedback'
import {
  UiButton,
  UiEnvironmentBadge,
  UiModal,
} from '@/shared/ui'

const props = defineProps<{
  open: boolean
  target: DeliveryRecord | null
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
}>()

const router = useRouter()
const preview = ref<RollbackPreview | null>(null)
const loading = ref(false)
const busy = ref(false)
const errorMessage = ref('')
const configStrategy = ref<RollbackConfigStrategy>('latest')
const confirmDisabled = computed(
  () => loading.value || busy.value || !preview.value?.allowed,
)

watch(
  () => [props.open, props.target?.id] as const,
  ([open]) => {
    if (!open || !props.target) return
    configStrategy.value = 'latest'
    preview.value = null
    errorMessage.value = ''
    void loadPreview()
  },
)

async function loadPreview() {
  if (!props.target || loading.value) return
  loading.value = true
  try {
    preview.value = await fetchRollbackPreview(props.target.id)
    errorMessage.value = preview.value.allowed
      ? ''
      : preview.value.disabled_reason
  } catch (error) {
    errorMessage.value = getErrorMessage(
      error,
      'Failed to validate this rollback',
    )
  } finally {
    loading.value = false
  }
}

async function submit() {
  if (!props.target || confirmDisabled.value) return
  busy.value = true
  errorMessage.value = ''
  try {
    const result = await rollbackDeliveryRecord(
      props.target.id,
      configStrategy.value,
    )
    emit('update:open', false)
    notify.success('Rollback started')
    await router.push({
      name: 'delivery-detail',
      params: { deliveryTargetId: result.id },
    })
  } catch (error) {
    errorMessage.value = getErrorMessage(error, 'Failed to start rollback')
  } finally {
    busy.value = false
  }
}

function shortImage(item: RollbackReleaseSummary) {
  const repository = item.image_repository.split('/').filter(Boolean).at(-1)
    || item.image_repository
  return item.image_tag ? `${repository}:${item.image_tag}` : repository || '—'
}
</script>

<template>
  <UiModal
    :open="open"
    title="Rollback Deployment"
    description="Replace the current deployment with the selected release."
    size="lg"
    :busy="busy"
    @update:open="emit('update:open', $event)"
  >
    <div class="rollback-form">
      <div v-if="loading" class="rollback-loading">
        Validating current deployment and image…
      </div>

      <template v-else-if="preview">
        <section v-if="preview.current" class="release-section">
          <div class="section-heading">
            <span class="section-label">Current Deployment</span>
            <UiEnvironmentBadge
              class="rollback-environment-badge"
              :name="preview.environment"
            />
          </div>
          <div class="release-card release-card--current">
            <span class="release-icon"><span class="current-dot" /></span>
            <div class="release-content">
              <strong>{{ preview.current.commit_message || `Commit ${shortCommitSha(preview.current.commit_sha)}` }}</strong>
              <span><GitBranch :size="15" /><code>{{ preview.current.git_branch }}</code></span>
              <span>
                <GitCommitHorizontal :size="15" />
                <code :title="preview.current.commit_sha">{{ shortCommitSha(preview.current.commit_sha) }}</code>
                <span>{{ preview.current.commit_message }}</span>
              </span>
              <span><Clock3 :size="15" />{{ formatDateTime(preview.current.deployed_at) }}</span>
            </div>
            <div class="release-side">
              <span class="release-badge">Current</span>
              <code>{{ shortImage(preview.current) }}</code>
            </div>
          </div>
        </section>

        <section class="release-section">
          <div class="section-heading">
            <span class="section-label">Rollback Target</span>
            <UiEnvironmentBadge
              class="rollback-environment-badge"
              :name="preview.environment"
            />
          </div>
          <div class="release-card">
            <span class="release-icon"><RotateCcw :size="20" /></span>
            <div class="release-content">
              <strong>{{ preview.target.commit_message || `Commit ${shortCommitSha(preview.target.commit_sha)}` }}</strong>
              <span><GitBranch :size="15" /><code>{{ preview.target.git_branch }}</code></span>
              <span>
                <GitCommitHorizontal :size="15" />
                <code :title="preview.target.commit_sha">{{ shortCommitSha(preview.target.commit_sha) }}</code>
                <span>{{ preview.target.commit_message }}</span>
              </span>
              <span><Clock3 :size="15" />{{ formatDateTime(preview.target.deployed_at) }}</span>
            </div>
            <div class="release-side">
              <span class="release-badge release-badge--previous">Previous</span>
              <code>{{ shortImage(preview.target) }}</code>
            </div>
          </div>
        </section>

        <fieldset class="config-strategies">
          <legend>Configuration</legend>
          <label
            class="config-card"
            :class="{ 'config-card--selected': configStrategy === 'latest' }"
          >
            <input v-model="configStrategy" type="radio" value="latest">
            <span>
              <strong>Use latest configuration</strong>
              <small>Use the service and environment settings currently saved in Project Settings.</small>
            </span>
          </label>
          <label
            class="config-card"
            :class="{ 'config-card--selected': configStrategy === 'target' }"
          >
            <input v-model="configStrategy" type="radio" value="target">
            <span>
              <strong>Use configuration from this deployment</strong>
              <small>Restore the service and environment settings captured with the rollback target.</small>
            </span>
          </label>
        </fieldset>
      </template>

      <div v-if="errorMessage" class="rollback-error" role="alert">
        {{ errorMessage }}
      </div>
    </div>

    <template #footer>
      <div class="rollback-footer">
        <UiButton :disabled="busy" @click="emit('update:open', false)">Cancel</UiButton>
        <UiButton
          variant="primary"
          :loading="busy"
          :disabled="confirmDisabled"
          @click="submit"
        >
          Rollback
        </UiButton>
      </div>
    </template>
  </UiModal>
</template>

<style scoped>
.rollback-form {
  display: grid;
  gap: 20px;
}

.rollback-loading {
  min-height: 220px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #71717a;
  font-size: 13px;
}

.section-heading {
  display: flex;
  align-items: center;
  gap: 8px;
}

.rollback-environment-badge {
  min-height: 24px;
  gap: 5px;
  padding: 1px 8px 1px 6px;
  font-size: 12px;
  line-height: 18px;
}

.rollback-environment-badge :deep(svg) {
  width: 14px;
  height: 14px;
}

.release-section {
  display: grid;
  gap: 9px;
}

.section-label,
.config-strategies legend {
  color: #52525b;
  font-size: 13px;
  font-weight: 600;
}

.release-card {
  display: grid;
  grid-template-columns: 34px minmax(0, 1fr) minmax(150px, auto);
  gap: 12px;
  padding: 15px;
  border: 1px solid #e4e4e7;
  border-radius: 10px;
  background: #fff;
}

.release-card--current {
  background: #fafafa;
}

.release-icon {
  width: 30px;
  height: 30px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: #27272a;
}

.current-dot {
  width: 12px;
  height: 12px;
  border: 4px solid #27272a;
  border-radius: 999px;
}

.release-content {
  min-width: 0;
  display: grid;
  gap: 7px;
  color: #52525b;
  font-size: 12px;
}

.release-content > strong,
.release-content > span {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.release-content > strong {
  color: #27272a;
  font-size: 13px;
}

.release-content > span {
  display: flex;
  align-items: center;
  gap: 7px;
}

.release-side {
  min-width: 0;
  display: flex;
  align-items: flex-end;
  flex-direction: column;
  justify-content: space-between;
  gap: 12px;
}

.release-side code {
  max-width: 220px;
  overflow: hidden;
  color: #52525b;
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.release-badge {
  padding: 3px 9px;
  border-radius: 999px;
  background: #27272a;
  color: #fff;
  font-size: 11px;
}

.release-badge--previous {
  background: #e4e4e7;
  color: #3f3f46;
}

.config-strategies {
  display: grid;
  gap: 10px;
  margin: 0;
  padding: 0;
  border: 0;
}

.config-strategies legend {
  margin-bottom: 10px;
  padding: 0;
}

.config-card {
  display: flex;
  align-items: flex-start;
  gap: 11px;
  padding: 13px 14px;
  border: 1px solid #e4e4e7;
  border-radius: 9px;
  cursor: pointer;
}

.config-card--selected {
  border-color: #27272a;
  box-shadow: 0 0 0 1px #27272a;
}

.config-card input {
  margin: 2px 0 0;
}

.config-card > span {
  display: grid;
  gap: 4px;
}

.config-card strong {
  font-size: 13px;
}

.config-card small {
  color: #71717a;
  font-size: 12px;
  line-height: 1.5;
}

.rollback-error {
  padding: 11px 13px;
  border: 1px solid #fecdd3;
  border-radius: 8px;
  background: #fff1f2;
  color: #be123c;
  font-size: 12px;
}

.rollback-footer {
  width: 100%;
  display: flex;
  justify-content: space-between;
  gap: 8px;
}

@media (max-width: 640px) {
  .release-card {
    grid-template-columns: 30px minmax(0, 1fr);
  }

  .release-side {
    grid-column: 2;
    align-items: flex-start;
  }
}
</style>
