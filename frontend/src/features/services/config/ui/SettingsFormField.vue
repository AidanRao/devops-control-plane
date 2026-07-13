<script setup lang="ts">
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
  <label class="settings-form-field" :class="{ 'settings-form-field--wide': wide }">
    <span class="settings-form-field__label">{{ label }}</span>
    <slot />
    <span v-if="hint" class="settings-form-field__hint">{{ hint }}</span>
  </label>
</template>

<style scoped>
.settings-form-field {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 6px;
}

.settings-form-field--wide {
  grid-column: 1 / -1;
}

.settings-form-field__label {
  font-size: 12px;
  font-weight: 500;
  color: #3f3f46;
}

.settings-form-field__hint {
  font-size: 11px;
  line-height: 1.45;
  color: #71717a;
}

.settings-form-field :deep(.el-input),
.settings-form-field :deep(.el-select),
.settings-form-field :deep(.el-input-number) {
  width: 100%;
}

.settings-form-field :deep(.el-input__wrapper),
.settings-form-field :deep(.el-select__wrapper),
.settings-form-field :deep(.el-input-number) {
  box-sizing: border-box;
  height: 38px;
  min-height: 38px;
  border-radius: 8px;
  box-shadow: 0 0 0 1px #e4e4e7 inset;
}

.settings-form-field :deep(.el-input__wrapper:hover),
.settings-form-field :deep(.el-select__wrapper:hover),
.settings-form-field :deep(.el-input-number:hover) {
  box-shadow: 0 0 0 1px #d4d4d8 inset;
}
</style>
