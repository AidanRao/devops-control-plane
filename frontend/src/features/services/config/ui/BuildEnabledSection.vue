<script setup lang="ts">
import { computed, inject, ref, type Ref } from 'vue'
import { ElSwitch } from 'element-plus'
import type { DockerService } from '@/entities/service'
import type { ServiceDefinitionForm } from '../model/serviceConfigForm'
import { UiButton } from '@/shared/ui'

const props = defineProps<{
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

const configDirty = inject<Ref<boolean>>('service-config-dirty', ref(false))

const displayValue = computed(() => (props.editing ? props.form.buildEnabled : props.service.build.enabled))

function handleValueChange(value: string | number | boolean) {
  if (!props.editing) {
    emit('edit')
  }
  props.form.buildEnabled = Boolean(value)
}
</script>

<template>
  <article class="build-enabled-section">
    <div class="build-enabled-section__body">
      <header class="build-enabled-section__header">
        <h3>镜像构建</h3>
        <p>启用后，服务可以通过 Git 仓库自动构建镜像。</p>
      </header>
      <div class="build-enabled-section__content">
        <label class="build-enabled-toggle">
          <ElSwitch
            :model-value="displayValue"
            :disabled="saving"
            @update:model-value="handleValueChange"
          />
          <span class="build-enabled-toggle__label">{{ displayValue ? '已启用' : '已禁用' }}</span>
        </label>
      </div>
    </div>
    <footer class="build-enabled-section__footer">
      <div class="build-enabled-section__footer-copy">构建配置可以在启用前预先完成</div>
      <UiButton
        size="sm"
        variant="primary"
        :disabled="!configDirty"
        :loading="saving"
        @click="emit('save')"
      >
        保存
      </UiButton>
    </footer>
  </article>
</template>

<style scoped>
.build-enabled-section {
  overflow: hidden;
  background: var(--ui-bg);
  border: 1px solid var(--ui-border);
  border-radius: var(--ui-radius-md);
  box-shadow: var(--ui-shadow-control);
}

.build-enabled-section__body {
  padding: 24px;
}

.build-enabled-section__header h3 {
  margin: 0;
  font-size: 17px;
  font-weight: 600;
  line-height: 1.35;
  color: var(--ui-text);
  letter-spacing: -0.01em;
}

.build-enabled-section__header p {
  max-width: 720px;
  margin: 8px 0 0;
  font-size: 13px;
  line-height: 1.6;
  color: var(--ui-text-secondary);
}

.build-enabled-section__content {
  margin-top: 18px;
}

.build-enabled-toggle {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
}

.build-enabled-toggle__label {
  font-size: 14px;
  color: var(--ui-text);
}

.build-enabled-section__footer {
  display: flex;
  min-height: 56px;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  box-sizing: border-box;
  padding: 10px 24px;
  background: var(--ui-bg-subtle);
  border-top: 1px solid var(--ui-border);
}

.build-enabled-section__footer-copy {
  min-width: 0;
  font-size: 12px;
  line-height: 1.5;
  color: var(--ui-text-secondary);
}

@media (max-width: 640px) {
  .build-enabled-section__body {
    padding: 20px;
  }

  .build-enabled-section__footer {
    padding: 12px 20px;
  }
}
</style>
