<script setup lang="ts">
import { ElInput } from 'element-plus'

defineOptions({ inheritAttrs: false })

const props = withDefaults(defineProps<{
  modelValue?: string | number
  type?: 'text' | 'textarea' | 'password' | 'number'
  placeholder?: string
  disabled?: boolean
  clearable?: boolean
  maxlength?: number | string
  showWordLimit?: boolean
  showPassword?: boolean
  rows?: number | string
  autosize?: boolean | { minRows?: number; maxRows?: number }
  modelModifiers?: { number?: boolean; trim?: boolean }
}>(), {
  modelValue: '',
  type: 'text',
  placeholder: '',
  disabled: false,
  clearable: false,
  maxlength: undefined,
  showWordLimit: false,
  showPassword: false,
  rows: 2,
  autosize: false,
  modelModifiers: () => ({}),
})

const emit = defineEmits<{
  'update:modelValue': [value: string | number]
  'change': [value: string]
  'blur': [event: FocusEvent]
  'focus': [event: FocusEvent]
}>()

function updateModelValue(value: string) {
  if (props.modelModifiers.trim) value = value.trim()
  if (props.modelModifiers.number && value !== '') {
    emit('update:modelValue', Number(value))
    return
  }
  emit('update:modelValue', value)
}
</script>

<template>
  <ElInput
    class="ui-input"
    v-bind="$attrs"
    :model-value="modelValue"
    :type="type"
    :placeholder="placeholder"
    :disabled="disabled"
    :clearable="clearable"
    :maxlength="maxlength"
    :show-word-limit="showWordLimit"
    :show-password="showPassword"
    :rows="Number(rows)"
    :autosize="autosize"
    @update:model-value="updateModelValue"
    @change="emit('change', $event)"
    @blur="emit('blur', $event)"
    @focus="emit('focus', $event)"
  >
    <template v-if="$slots.prefix" #prefix><slot name="prefix" /></template>
    <template v-if="$slots.suffix" #suffix><slot name="suffix" /></template>
  </ElInput>
</template>

<style scoped>
.ui-input { width: 100%; }
.ui-input :deep(.el-input__wrapper),
.ui-input :deep(.el-textarea__inner) {
  border-radius: var(--ui-radius-sm);
  box-shadow: 0 0 0 1px var(--ui-border) inset;
}
.ui-input :deep(.el-input__wrapper) { min-height: var(--ui-control-lg); padding: 0 12px; }
.ui-input :deep(.el-input__wrapper:hover),
.ui-input :deep(.el-textarea__inner:hover) { box-shadow: 0 0 0 1px var(--ui-border-hover) inset; }
.ui-input :deep(.el-input__wrapper.is-focus),
.ui-input :deep(.el-textarea__inner:focus) { box-shadow: 0 0 0 1px var(--ui-text) inset, 0 0 0 3px var(--ui-focus-ring); }
.ui-input :deep(.el-textarea__inner) { padding: 10px 12px; line-height: 1.55; }
</style>
