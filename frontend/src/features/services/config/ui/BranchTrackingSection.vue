<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ElOption, ElSwitch } from 'element-plus'
import { GitBranch } from 'lucide-vue-next'
import type { BranchMatchOperator, DockerService, ServiceEnvironment } from '@/entities/service'
import { fetchImageBuildBranches } from '@/entities/image-build'
import type { ServiceEnvironmentForm } from '../model/serviceConfigForm'
import SettingsCard from './SettingsCard.vue'
import { UiSelect } from '@/shared/ui'

const props = defineProps<{
  service: DockerService
  environment: ServiceEnvironment
  editing: boolean
  saving: boolean
  form: ServiceEnvironmentForm
}>()

const emit = defineEmits<{ edit: []; cancel: []; save: [] }>()
const branchOptions = ref<string[]>([])
const loading = ref(false)

const operatorLabels: Record<BranchMatchOperator, string> = {
  is: 'Branch is',
  is_not: 'Branch is not',
  in: 'Branch in',
  not_in: 'Branch not in',
}

const activeTracking = computed(() => (
  props.editing
    ? {
        enabled: props.form.branchTrackingEnabled,
        operator: props.form.branchMatchOperator,
        branches: props.form.branchMatchValues,
      }
    : props.environment.branch_tracking
))
const isMultiple = computed(() => ['in', 'not_in'].includes(props.form.branchMatchOperator))
const singleBranch = computed({
  get: () => props.form.branchMatchValues[0] ?? '',
  set: (value: string) => { props.form.branchMatchValues = value ? [value] : [] },
})
const previewBranches = computed(() => activeTracking.value.branches.length
  ? activeTracking.value.branches
  : ['No branch selected'])

async function loadBranches() {
  if (!props.service.build.enabled || loading.value) return
  loading.value = true
  try {
    const items = await fetchImageBuildBranches(props.service.project_id, props.service.id)
    branchOptions.value = items.map((item) => item.name)
  } finally {
    loading.value = false
  }
}

function startEdit() {
  emit('edit')
  void loadBranches()
}

watch(() => props.form.branchMatchOperator, () => {
  if (!isMultiple.value) props.form.branchMatchValues = props.form.branchMatchValues.slice(0, 1)
})
</script>

<template>
  <SettingsCard
    title="Branch Tracking"
    :description="`Configure which Git branches automatically deploy to ${environment.environment_name}.`"
    footer-text="GitHub branch push events trigger one image build and deploy its result to this environment"
    :editing="editing"
    :saving="saving"
    :editable="service.build.enabled"
    @edit="startEdit"
    @cancel="emit('cancel')"
    @save="emit('save')"
  >
    <div class="branch-tracking-content">
      <p class="deployment-preview">
        Every commit pushed to
        <template v-if="activeTracking.operator === 'is'">
          the <code>{{ previewBranches[0] }}</code> branch
        </template>
        <template v-else-if="activeTracking.operator === 'is_not'">
          any branch except <code>{{ previewBranches[0] }}</code>
        </template>
        <template v-else-if="activeTracking.operator === 'in'">
          <code>{{ previewBranches.join(', ') }}</code>
        </template>
        <template v-else>
          any branch except <code>{{ previewBranches.join(', ') }}</code>
        </template>
        will create a <strong>{{ environment.environment_name }}</strong> Deployment.
      </p>

      <div class="branch-rule" :class="{ 'is-disabled': !activeTracking.enabled }">
        <span class="branch-rule__icon"><GitBranch :size="19" /></span>
        <template v-if="editing">
          <UiSelect
            v-model="form.branchMatchOperator"
            :disabled="!form.branchTrackingEnabled"
            class="branch-rule__operator"
            aria-label="Branch match operator"
          >
            <ElOption
              v-for="(label, value) in operatorLabels"
              :key="value"
              :label="label"
              :value="value"
            />
          </UiSelect>
          <UiSelect
            v-if="isMultiple"
            v-model="form.branchMatchValues"
            multiple
            filterable
            allow-create
            default-first-option
            :loading="loading"
            :disabled="!form.branchTrackingEnabled"
            placeholder="Select or enter branches"
            class="branch-rule__values"
          >
            <ElOption v-for="branch in branchOptions" :key="branch" :label="branch" :value="branch" />
          </UiSelect>
          <UiSelect
            v-else
            v-model="singleBranch"
            filterable
            allow-create
            default-first-option
            :loading="loading"
            :disabled="!form.branchTrackingEnabled"
            placeholder="Select or enter a branch"
            class="branch-rule__values"
          >
            <ElOption v-for="branch in branchOptions" :key="branch" :label="branch" :value="branch" />
          </UiSelect>
        </template>
        <template v-else>
          <span class="branch-rule__operator-preview">
            {{ operatorLabels[environment.branch_tracking.operator] }}
          </span>
          <span class="branch-rule__values-preview">
            <code v-for="branch in previewBranches" :key="branch">{{ branch }}</code>
          </span>
        </template>
      </div>

      <div class="automatic-deployment">
        <div class="automatic-deployment__copy">
          <strong>Automatic Build &amp; Deployment</strong>
          <span>
            Build a new image after every matching push, then deploy it to
            <code>{{ environment.environment_name }}</code>.
          </span>
        </div>
        <div class="automatic-deployment__state">
          <span>{{ activeTracking.enabled ? 'Enabled' : 'Disabled' }}</span>
          <ElSwitch
            v-if="editing"
            v-model="form.branchTrackingEnabled"
            aria-label="Automatic build and deployment"
          />
          <span
            v-else
            class="preview-switch"
            :class="{ 'is-enabled': activeTracking.enabled }"
            aria-hidden="true"
          ><i /></span>
        </div>
      </div>
    </div>

    <p v-if="!service.build.enabled" class="tracking-warning">
      Enable image builds in Build and Deployment before configuring branch tracking.
    </p>
  </SettingsCard>
</template>

<style scoped>
.branch-tracking-content {
  display: grid;
  gap: 22px;
}

.deployment-preview {
  margin: 0;
  font-size: 14px;
  line-height: 1.7;
  color: #27272a;
}

.deployment-preview code,
.automatic-deployment code {
  padding: 2px 6px;
  font-family: "Geist Mono", ui-monospace, monospace;
  font-size: 0.92em;
  background: #f4f4f5;
  border-radius: 5px;
}

.deployment-preview strong {
  font-weight: 600;
  text-transform: capitalize;
}

.branch-rule {
  display: grid;
  grid-template-columns: 52px 210px minmax(0, 1fr);
  min-height: 48px;
  overflow: hidden;
  background: #fff;
  border: 1px solid #dedee3;
  border-radius: 9px;
  transition: opacity 0.2s ease;
}

.branch-rule.is-disabled {
  opacity: 0.55;
}

.branch-rule__icon {
  display: grid;
  place-items: center;
  color: #71717a;
  background: #f7f7f8;
  border-right: 1px solid #e4e4e7;
}

.branch-rule__operator-preview,
.branch-rule__values-preview {
  display: flex;
  min-width: 0;
  align-items: center;
  padding: 0 16px;
  font-size: 13px;
}

.branch-rule__operator-preview {
  color: #52525b;
  background: #fafafa;
  border-right: 1px solid #e4e4e7;
}

.branch-rule__values-preview {
  flex-wrap: wrap;
  gap: 8px;
}

.branch-rule__values-preview code {
  overflow: hidden;
  font-family: "Geist Mono", ui-monospace, monospace;
  color: #18181b;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.branch-rule__operator {
  position: relative;
  width: 100%;
}

.branch-rule__operator::after {
  position: absolute;
  z-index: 2;
  top: 0;
  right: -1px;
  bottom: 0;
  width: 1px;
  pointer-events: none;
  content: "";
  background: #e4e4e7;
}

.branch-rule :deep(.el-select__wrapper) {
  min-height: 48px;
  border: 0;
  border-radius: 0 !important;
  box-shadow: none !important;
}

.branch-rule__operator :deep(.el-select__wrapper) {
  background: #fafafa;
}

.automatic-deployment {
  display: flex;
  min-height: 94px;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  box-sizing: border-box;
  padding: 20px 22px;
  border: 1px solid #dedee3;
  border-radius: 9px;
}

.automatic-deployment__copy {
  display: grid;
  gap: 7px;
}

.automatic-deployment__copy strong {
  font-size: 14px;
  color: #18181b;
}

.automatic-deployment__copy span {
  font-size: 13px;
  line-height: 1.6;
  color: #52525b;
}

.automatic-deployment__state {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 14px;
  font-size: 13px;
  font-weight: 500;
  color: #71717a;
}

.preview-switch {
  position: relative;
  display: inline-flex;
  width: 40px;
  height: 22px;
  padding: 2px;
  box-sizing: border-box;
  background: #d4d4d8;
  border-radius: 999px;
}

.preview-switch i {
  width: 18px;
  height: 18px;
  background: #fff;
  border-radius: 50%;
  box-shadow: 0 1px 3px rgb(0 0 0 / 18%);
  transition: transform 0.2s ease;
}

.preview-switch.is-enabled {
  background: #0070f3;
}

.preview-switch.is-enabled i {
  transform: translateX(18px);
}

.tracking-warning {
  margin: 14px 0 0;
  font-size: 12px;
  color: #b45309;
}

@media (max-width: 720px) {
  .branch-rule {
    grid-template-columns: 48px minmax(0, 1fr);
  }

  .branch-rule__values,
  .branch-rule__values-preview {
    grid-column: 1 / -1;
    min-height: 48px;
    border-top: 1px solid #e4e4e7;
  }

  .automatic-deployment {
    align-items: flex-start;
    flex-direction: column;
  }

  .automatic-deployment__state {
    width: 100%;
    justify-content: space-between;
  }
}
</style>
