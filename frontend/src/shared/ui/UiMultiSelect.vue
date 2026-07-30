<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuItemIndicator,
  DropdownMenuPortal,
  DropdownMenuRoot,
  DropdownMenuTrigger,
} from 'reka-ui'
import { Check, ChevronDown } from 'lucide-vue-next'

export interface UiMultiSelectOption {
  value: string
  label: string
  color?: string
  disabled?: boolean
}

const props = withDefaults(defineProps<{
  modelValue: string[]
  options: UiMultiSelectOption[]
  label: string
  ariaLabel?: string
  align?: 'start' | 'center' | 'end'
}>(), {
  ariaLabel: '',
  align: 'start',
})

const emit = defineEmits<{
  'update:modelValue': [value: string[]]
  change: [value: string[]]
}>()

const open = ref(false)
const selectedOptions = computed(() => {
  const selected = new Set(props.modelValue)
  return props.options.filter(option => selected.has(option.value))
})
const enabledOptionValues = computed(() =>
  props.options.filter(option => !option.disabled).map(option => option.value),
)
const allEnabledSelected = computed(() =>
  enabledOptionValues.value.length > 0
  && enabledOptionValues.value.every(value => props.modelValue.includes(value)),
)
const summary = computed(() => `${selectedOptions.value.length}/${props.options.length}`)
const visibleColors = computed(() =>
  selectedOptions.value.filter(option => option.color).slice(0, 5),
)

function updateValue(value: string[]) {
  emit('update:modelValue', value)
  emit('change', value)
}

function toggleOption(option: UiMultiSelectOption, checked: boolean) {
  if (option.disabled) return
  if (checked) {
    updateValue([...new Set([...props.modelValue, option.value])])
    return
  }
  updateValue(props.modelValue.filter(value => value !== option.value))
}

function optionActionLabel(option: UiMultiSelectOption) {
  return props.modelValue.includes(option.value) && !allEnabledSelected.value
    ? 'Check All'
    : 'Only'
}

function applyOptionAction(option: UiMultiSelectOption) {
  if (option.disabled) return
  if (optionActionLabel(option) === 'Check All') {
    updateValue(enabledOptionValues.value)
    return
  }
  updateValue([option.value])
}

function keepOpen(event: Event) {
  event.preventDefault()
}
</script>

<template>
  <DropdownMenuRoot v-model:open="open">
    <DropdownMenuTrigger
      class="ui-multi-select-trigger"
      :aria-label="ariaLabel || label"
    >
      <span v-if="visibleColors.length" class="ui-multi-select-colors" aria-hidden="true">
        <span
          v-for="option in visibleColors"
          :key="option.value"
          class="ui-multi-select-color"
          :style="{ backgroundColor: option.color }"
        />
      </span>
      <span class="ui-multi-select-label">{{ label }}</span>
      <span class="ui-multi-select-summary">{{ summary }}</span>
      <ChevronDown
        class="ui-multi-select-chevron"
        :class="{ 'is-open': open }"
        :size="16"
        aria-hidden="true"
      />
    </DropdownMenuTrigger>

    <DropdownMenuPortal>
      <DropdownMenuContent
        class="ui-multi-select-content"
        :align="align"
        :side-offset="7"
      >
        <div
          v-for="option in options"
          :key="option.value"
          class="ui-multi-select-option-row"
        >
          <DropdownMenuCheckboxItem
            class="ui-multi-select-checkbox"
            :disabled="option.disabled"
            :model-value="modelValue.includes(option.value)"
            :aria-label="option.label"
            @select="keepOpen"
            @update:model-value="toggleOption(option, $event)"
          >
            <span class="ui-multi-select-check" aria-hidden="true">
              <DropdownMenuItemIndicator class="ui-multi-select-check-indicator">
                <Check :size="15" stroke-width="3" />
              </DropdownMenuItemIndicator>
            </span>
          </DropdownMenuCheckboxItem>
          <button
            class="ui-multi-select-option"
            type="button"
            tabindex="-1"
            :disabled="option.disabled"
            :aria-label="`${optionActionLabel(option)}: ${option.label}`"
            @pointerdown.prevent
            @click.stop="applyOptionAction(option)"
          >
            <span
              v-if="option.color"
              class="ui-multi-select-option-color"
              :style="{ backgroundColor: option.color }"
              aria-hidden="true"
            />
            <span class="ui-multi-select-option-label">{{ option.label }}</span>
            <span
              v-if="!option.disabled"
              class="ui-multi-select-option-action"
              aria-hidden="true"
            >
              {{ optionActionLabel(option) }}
            </span>
          </button>
          <span
            v-if="!option.disabled"
            class="ui-multi-select-checkbox-action"
            aria-hidden="true"
          >
            {{ modelValue.includes(option.value) ? 'Uncheck' : 'Check' }}
          </span>
        </div>
      </DropdownMenuContent>
    </DropdownMenuPortal>
  </DropdownMenuRoot>
</template>

<style scoped>
.ui-multi-select-trigger {
  box-sizing: border-box;
  width: 100%;
  min-height: 40px;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 11px;
  border: 1px solid var(--ui-border);
  border-radius: 9px;
  background: var(--ui-bg);
  color: var(--ui-text);
  font: inherit;
  cursor: pointer;
  transition:
    border-color var(--ui-duration-fast) var(--ui-ease),
    box-shadow var(--ui-duration-fast) var(--ui-ease);
}

.ui-multi-select-trigger:hover {
  border-color: var(--ui-border-hover);
}

.ui-multi-select-trigger:focus-visible,
.ui-multi-select-trigger[data-state='open'] {
  outline: none;
  border-color: var(--ui-text);
  box-shadow: var(--ui-focus-ring);
}

.ui-multi-select-colors {
  display: inline-flex;
  align-items: center;
  padding-left: 2px;
}

.ui-multi-select-color {
  width: 11px;
  height: 11px;
  margin-left: -3px;
  border: 1.5px solid var(--ui-bg);
  border-radius: 999px;
}

.ui-multi-select-color:first-child {
  margin-left: 0;
}

.ui-multi-select-label {
  flex: 0 0 auto;
  min-width: 0;
  overflow: hidden;
  font-size: 14px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ui-multi-select-summary {
  flex: 0 0 auto;
  padding: 2px 7px;
  border-radius: 999px;
  background: #f4f4f5;
  color: #52525b;
  font-size: 12px;
  font-weight: 600;
}

.ui-multi-select-chevron {
  flex: 0 0 auto;
  margin-left: auto;
  color: var(--ui-text-secondary);
  transition: transform var(--ui-duration-fast) var(--ui-ease);
}

.ui-multi-select-chevron.is-open {
  transform: rotate(180deg);
}
</style>

<style>
.ui-multi-select-content {
  box-sizing: border-box;
  min-width: max(var(--reka-dropdown-menu-trigger-width), 240px);
  max-height: min(360px, var(--reka-dropdown-menu-content-available-height));
  overflow-y: auto;
  padding: 6px;
  border: 1px solid var(--ui-border);
  border-radius: 11px;
  background: var(--ui-bg);
  box-shadow: var(--ui-shadow-popup);
  z-index: var(--ui-z-element-popper);
  transform-origin: var(--reka-dropdown-menu-content-transform-origin);
}

.ui-multi-select-content[data-state='open'] {
  animation: ui-multi-select-in var(--ui-duration-fast) var(--ui-ease);
}

.ui-multi-select-option-row {
  position: relative;
  min-height: 36px;
  display: flex;
  align-items: stretch;
  gap: 4px;
}

.ui-multi-select-checkbox {
  width: 29px;
  flex: 0 0 29px;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  border-radius: 7px;
  cursor: pointer;
  user-select: none;
  outline: none;
}

.ui-multi-select-checkbox[data-disabled] {
  cursor: not-allowed;
}

.ui-multi-select-checkbox:focus-visible {
  box-shadow: var(--ui-focus-ring);
}

.ui-multi-select-option {
  min-width: 0;
  flex: 1 1 auto;
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 0 9px;
  border: 0;
  border-radius: 7px;
  background: transparent;
  color: var(--ui-text);
  font: inherit;
  font-size: 14px;
  line-height: 20px;
  text-align: left;
  cursor: pointer;
  user-select: none;
  outline: none;
}

.ui-multi-select-option:hover,
.ui-multi-select-option:focus-visible {
  background: #f4f4f5;
}

.ui-multi-select-option:disabled {
  color: var(--ui-text-tertiary);
  cursor: not-allowed;
}

.ui-multi-select-check {
  width: 20px;
  height: 20px;
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border: 1px solid #a1a1aa;
  border-radius: 5px;
  background: var(--ui-bg);
  color: transparent;
}

.ui-multi-select-checkbox[data-state='checked'] .ui-multi-select-check {
  border-color: #18181b;
  background: #18181b;
  color: #fff;
}

.ui-multi-select-check-indicator {
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.ui-multi-select-option-color {
  width: 10px;
  height: 10px;
  flex: 0 0 auto;
  border-radius: 999px;
}

.ui-multi-select-option-label {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ui-multi-select-option-action {
  width: 58px;
  flex: 0 0 58px;
  margin-left: auto;
  padding: 2px 3px;
  color: #71717a;
  font-size: 12px;
  text-align: right;
  opacity: 0;
  transition: opacity var(--ui-duration-fast) var(--ui-ease);
}

.ui-multi-select-option:hover .ui-multi-select-option-action,
.ui-multi-select-option:focus-visible .ui-multi-select-option-action {
  opacity: 1;
}

.ui-multi-select-checkbox-action {
  position: absolute;
  top: 50%;
  right: 12px;
  z-index: 1;
  transform: translateY(-50%);
  color: #71717a;
  font-size: 12px;
  opacity: 0;
  pointer-events: none;
  transition: opacity var(--ui-duration-fast) var(--ui-ease);
}

.ui-multi-select-checkbox:hover ~ .ui-multi-select-checkbox-action,
.ui-multi-select-checkbox:focus-visible ~ .ui-multi-select-checkbox-action {
  opacity: 1;
}

@keyframes ui-multi-select-in {
  from {
    opacity: 0;
    transform: translateY(-2px) scale(.98);
  }

  to {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}
</style>
