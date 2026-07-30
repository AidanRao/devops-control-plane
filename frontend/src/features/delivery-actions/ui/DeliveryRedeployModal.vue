<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  Clock3,
  GitBranch,
  GitCommitHorizontal,
} from 'lucide-vue-next'
import {
  redeployDeliveryRecord,
  type DeliveryRecordDetail,
  type RedeployImageStrategy,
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
  record: DeliveryRecordDetail | null
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
}>()

const router = useRouter()
const busy = ref(false)
const imageStrategy = ref<RedeployImageStrategy>('rebuild')
const canReuseImage = computed(
  () => props.record?.build?.status === 'Succeeded'
    && Boolean(props.record.build.resolved_image),
)

watch(() => props.open, (open) => {
  if (open) imageStrategy.value = 'rebuild'
})

async function submit() {
  if (!props.record || busy.value) return
  busy.value = true
  try {
    const result = await redeployDeliveryRecord(
      props.record.id,
      imageStrategy.value,
    )
    emit('update:open', false)
    notify.success('Redeployment started')
    await router.push({
      name: 'delivery-detail',
      params: { deliveryTargetId: result.id },
    })
  } catch (error) {
    notify.error(getErrorMessage(error, 'Failed to start redeployment'))
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <UiModal
    v-if="record"
    :open="open"
    title="Redeploy"
    description="Create a new deployment with the same source code as your current one but with the latest Project Settings."
    size="lg"
    :busy="busy"
    @update:open="emit('update:open', $event)"
  >
    <div class="redeploy-form">
      <section class="redeploy-section">
        <span class="redeploy-label">Environment</span>
        <div class="redeploy-environment">
          <UiEnvironmentBadge :name="record.environment" />
          <span>Current environment</span>
        </div>
      </section>

      <section class="redeploy-source">
        <div class="redeploy-source__title">
          <span class="source-radio" />
          <strong>{{ record.commit_message || `Commit ${record.commit_sha.slice(0, 7)}` }}</strong>
          <span>Current source</span>
        </div>
        <div><GitBranch :size="17" /><code>{{ record.git_branch }}</code></div>
        <div>
          <GitCommitHorizontal :size="17" />
          <code :title="record.commit_sha">{{ shortCommitSha(record.commit_sha) }}</code>
          <span>{{ record.commit_message }}</span>
        </div>
        <div><Clock3 :size="17" /><span>{{ formatDateTime(record.pushed_at) }}</span></div>
      </section>

      <fieldset class="redeploy-strategies">
        <legend>Image strategy</legend>
        <label
          class="strategy-card"
          :class="{ 'strategy-card--selected': imageStrategy === 'rebuild' }"
        >
          <input v-model="imageStrategy" type="radio" value="rebuild">
          <span>
            <strong>Rebuild from source</strong>
            <small>Build the same commit again with the latest build settings.</small>
          </span>
        </label>
        <label
          class="strategy-card"
          :class="{
            'strategy-card--selected': imageStrategy === 'reuse_existing',
            'strategy-card--disabled': !canReuseImage,
          }"
        >
          <input
            v-model="imageStrategy"
            type="radio"
            value="reuse_existing"
            :disabled="!canReuseImage"
          >
          <span>
            <strong>Use existing image</strong>
            <small v-if="canReuseImage">
              Skip the build and deploy <code>{{ record.build?.image_tag }}</code> with the latest runtime settings.
            </small>
            <small v-else>A successful existing image is not available for this deployment.</small>
          </span>
        </label>
      </fieldset>
    </div>

    <template #footer>
      <div class="redeploy-footer">
        <UiButton :disabled="busy" @click="emit('update:open', false)">Cancel</UiButton>
        <UiButton variant="primary" :loading="busy" @click="submit">Redeploy</UiButton>
      </div>
    </template>
  </UiModal>
</template>

<style scoped>
.redeploy-form {
  display: grid;
  gap: 22px;
}

.redeploy-section,
.redeploy-strategies {
  display: grid;
  gap: 12px;
}

.redeploy-label,
.redeploy-strategies legend {
  padding: 0;
  color: #52525b;
  font-size: 13px;
  font-weight: 600;
}

.redeploy-strategies legend {
  margin-bottom: 8px;
}

.redeploy-environment {
  min-height: 52px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 14px;
  border: 1px solid #e4e4e7;
  border-radius: 9px;
}

.redeploy-environment > span {
  color: #71717a;
  font-size: 12px;
}

.redeploy-source {
  display: grid;
  gap: 10px;
  padding: 16px;
  border: 1px solid #e4e4e7;
  border-radius: 10px;
  color: #52525b;
}

.redeploy-source > div {
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 9px;
  font-size: 13px;
}

.redeploy-source__title {
  color: #27272a;
}

.redeploy-source__title > strong {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.redeploy-source__title > span:last-child {
  margin-left: auto;
  padding: 3px 8px;
  border-radius: 999px;
  background: #dbeafe;
  color: #2563eb;
  font-size: 11px;
}

.source-radio {
  width: 13px;
  height: 13px;
  flex: 0 0 auto;
  box-sizing: border-box;
  border: 4px solid #27272a;
  border-radius: 999px;
}

.redeploy-source code,
.redeploy-source > div > span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.redeploy-strategies {
  margin: 0;
  padding: 0;
  border: 0;
}

.strategy-card {
  display: flex;
  align-items: flex-start;
  gap: 11px;
  padding: 14px;
  border: 1px solid #e4e4e7;
  border-radius: 9px;
  cursor: pointer;
}

.strategy-card--selected {
  border-color: #27272a;
  box-shadow: 0 0 0 1px #27272a;
}

.strategy-card--disabled {
  background: #fafafa;
  cursor: not-allowed;
  opacity: .6;
}

.strategy-card input {
  margin: 2px 0 0;
}

.strategy-card > span {
  display: grid;
  gap: 4px;
}

.strategy-card strong {
  font-size: 13px;
}

.strategy-card small {
  color: #71717a;
  font-size: 12px;
  line-height: 1.5;
}

.redeploy-footer {
  width: 100%;
  display: flex;
  justify-content: space-between;
  gap: 8px;
}
</style>
