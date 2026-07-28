<script setup lang="ts">
withDefaults(defineProps<{
  label: string
  for?: string
  description?: string
  error?: string
  required?: boolean
}>(), {
  for: undefined,
  description: '',
  error: '',
  required: false,
})
</script>

<template>
  <div class="ui-form-field" :data-invalid="Boolean(error)">
    <label class="ui-form-field__label" :for="$props.for">
      {{ label }}<span v-if="required" aria-hidden="true"> *</span>
    </label>
    <p v-if="description" class="ui-form-field__description">{{ description }}</p>
    <slot />
    <p v-if="error" class="ui-form-field__error" role="alert">{{ error }}</p>
  </div>
</template>

<style scoped>
.ui-form-field { display: grid; gap: 8px; min-width: 0; }
.ui-form-field__label { font-size: 13px; font-weight: 500; line-height: 18px; color: var(--ui-text); }
.ui-form-field__description,
.ui-form-field__error { margin: -2px 0 0; font-size: 12px; line-height: 18px; }
.ui-form-field__description { color: var(--ui-text-secondary); }
.ui-form-field__error { color: var(--ui-danger); }
.ui-form-field[data-invalid="true"] :deep(.el-input__wrapper),
.ui-form-field[data-invalid="true"] :deep(.el-select__wrapper) {
  box-shadow: 0 0 0 1px var(--ui-danger) inset;
}
</style>
