<script setup lang="ts">
import { UiFormField } from '@/shared/ui'

withDefaults(defineProps<{
  label: string
  hint?: string
  wide?: boolean
}>(), {
  hint: '',
  wide: false,
})
</script>

<template>
  <UiFormField
    class="settings-form-field"
    :class="{ 'settings-form-field--wide': wide }"
    :label="label"
    :description="hint"
  >
    <slot />
  </UiFormField>
</template>

<style scoped>
.settings-form-field { min-width: 0; }
.settings-form-field--wide { grid-column: 1 / -1; }
.settings-form-field :deep(.el-input),
.settings-form-field :deep(.el-select),
.settings-form-field :deep(.el-input-number) { width: 100%; }
</style>
