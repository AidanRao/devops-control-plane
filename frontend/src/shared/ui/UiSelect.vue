<script setup lang="ts">
import { ElOption, ElSelect } from 'element-plus'

export interface UiSelectOption {
  value: string | number | boolean
  label: string
  disabled?: boolean
}

defineOptions({ inheritAttrs: false })

withDefaults(defineProps<{
  modelValue?: any
  options?: UiSelectOption[]
  placeholder?: string
  disabled?: boolean
  clearable?: boolean
  filterable?: boolean
  multiple?: boolean
  loading?: boolean
}>(), {
  options: () => [],
  placeholder: '请选择',
  disabled: false,
  clearable: false,
  filterable: false,
  multiple: false,
  loading: false,
})

const emit = defineEmits<{
  'update:modelValue': [value: any]
  'change': [value: any]
}>()
</script>

<template>
  <ElSelect
    class="ui-select"
    v-bind="$attrs"
    :model-value="modelValue"
    :placeholder="placeholder"
    :disabled="disabled"
    :clearable="clearable"
    :filterable="filterable"
    :multiple="multiple"
    :loading="loading"
    @update:model-value="emit('update:modelValue', $event)"
    @change="emit('change', $event)"
  >
    <slot>
      <ElOption
        v-for="option in options"
        :key="String(option.value)"
        :label="option.label"
        :value="option.value"
        :disabled="option.disabled"
      />
    </slot>
  </ElSelect>
</template>

<style scoped>
.ui-select { width: 100%; }
.ui-select :deep(.el-select__wrapper) {
  min-height: var(--ui-control-lg);
  padding: 0 12px;
  border-radius: var(--ui-radius-sm);
  box-shadow: 0 0 0 1px var(--ui-border) inset;
}
.ui-select :deep(.el-select__wrapper:hover) { box-shadow: 0 0 0 1px var(--ui-border-hover) inset; }
.ui-select :deep(.el-select__wrapper.is-focused) { box-shadow: 0 0 0 1px var(--ui-text) inset, 0 0 0 3px var(--ui-focus-ring); }
</style>
