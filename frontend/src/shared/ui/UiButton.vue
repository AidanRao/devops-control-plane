<script setup lang="ts">
import { LoaderCircle } from 'lucide-vue-next'

withDefaults(defineProps<{
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger'
  size?: 'sm' | 'md'
  type?: 'button' | 'submit' | 'reset'
  loading?: boolean
  disabled?: boolean
  form?: string
}>(), {
  variant: 'secondary',
  size: 'md',
  type: 'button',
  loading: false,
  disabled: false,
  form: undefined,
})
</script>

<template>
  <button
    class="ui-button"
    :class="[`ui-button--${variant}`, `ui-button--${size}`]"
    :type="type"
    :form="form"
    :disabled="disabled || loading"
    :aria-busy="loading || undefined"
  >
    <LoaderCircle v-if="loading" class="ui-button__spinner" :size="16" aria-hidden="true" />
    <slot name="icon" />
    <span><slot /></span>
  </button>
</template>

<style scoped>
.ui-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-width: 0;
  box-sizing: border-box;
  padding: 0 14px;
  font: 500 14px/1 var(--app-font-sans);
  white-space: nowrap;
  cursor: pointer;
  border: 1px solid transparent;
  border-radius: var(--ui-radius-sm);
  transition:
    background-color var(--ui-duration-fast) var(--ui-ease),
    border-color var(--ui-duration-fast) var(--ui-ease),
    color var(--ui-duration-fast) var(--ui-ease),
    box-shadow var(--ui-duration-fast) var(--ui-ease);
}

.ui-button--sm { height: var(--ui-control-sm); padding: 0 12px; font-size: 13px; }
.ui-button--md { height: var(--ui-control-md); }
.ui-button--primary { color: #fff; background: var(--ui-primary); border-color: var(--ui-primary); }
.ui-button--primary:hover:not(:disabled) { background: var(--ui-primary-hover); border-color: var(--ui-primary-hover); }
.ui-button--secondary { color: var(--ui-text); background: var(--ui-bg); border-color: var(--ui-border); box-shadow: var(--ui-shadow-control); }
.ui-button--secondary:hover:not(:disabled) { background: var(--ui-bg-subtle); border-color: var(--ui-border-hover); }
.ui-button--ghost { color: var(--ui-text-secondary); background: transparent; }
.ui-button--ghost:hover:not(:disabled) { color: var(--ui-text); background: var(--ui-bg-hover); }
.ui-button--danger { color: #fff; background: var(--ui-danger); border-color: var(--ui-danger); }
.ui-button--danger:hover:not(:disabled) { background: var(--ui-danger-hover); border-color: var(--ui-danger-hover); }
.ui-button:focus-visible { outline: none; box-shadow: 0 0 0 3px var(--ui-focus-ring); }
.ui-button:disabled { cursor: not-allowed; opacity: .55; }
.ui-button__spinner { flex: none; animation: ui-spin .8s linear infinite; }

@keyframes ui-spin { to { transform: rotate(360deg); } }
</style>

