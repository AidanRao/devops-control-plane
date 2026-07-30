<script setup lang="ts">
import { ElTooltip } from 'element-plus'
import { DropdownMenuItem } from 'reka-ui'

withDefaults(defineProps<{
  disabled?: boolean
  danger?: boolean
  tooltip?: string
}>(), {
  disabled: false,
  danger: false,
  tooltip: '',
})

const emit = defineEmits<{
  select: [event: Event]
}>()
</script>

<template>
  <DropdownMenuItem
    class="ui-menu-item"
    :class="{ 'ui-menu-item--danger': danger }"
    :disabled="disabled"
    @select="emit('select', $event)"
  >
    <ElTooltip
      :disabled="!tooltip"
      :content="tooltip"
      placement="left"
      :show-after="250"
    >
      <span class="ui-menu-item__label"><slot /></span>
    </ElTooltip>
    <span v-if="$slots.suffix" class="ui-menu-item__suffix"><slot name="suffix" /></span>
  </DropdownMenuItem>
</template>

<style scoped>
.ui-menu-item {
  height: 36px;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 10px;
  border-radius: 6px;
  color: var(--ui-text);
  font-size: 14px;
  line-height: 20px;
  cursor: pointer;
  user-select: none;
  outline: none;
}

.ui-menu-item[data-highlighted] {
  background: rgb(0 0 0 / 4%);
}

.ui-menu-item[data-disabled] {
  color: var(--ui-text-tertiary);
  cursor: not-allowed;
}

.ui-menu-item[data-disabled][data-highlighted] {
  background: transparent;
}

.ui-menu-item--danger {
  color: var(--ui-danger);
}

.ui-menu-item--danger[data-disabled] {
  color: var(--ui-text-tertiary);
}

.ui-menu-item__label {
  min-width: 0;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  overflow: hidden;
  white-space: nowrap;
}

.ui-menu-item__suffix {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  color: var(--ui-text-secondary);
}

.ui-menu-item__suffix :deep(svg) {
  width: 16px;
  height: 16px;
}
</style>
