<script setup lang="ts">
import {
  ToastClose,
  ToastDescription,
  ToastRoot,
  ToastTitle,
} from 'reka-ui'
import { CheckCircle2, CircleAlert, Info, TriangleAlert, X } from 'lucide-vue-next'
import type { ToastItem } from '@/shared/lib/uiFeedback'

const props = defineProps<{ item: ToastItem }>()
const emit = defineEmits<{ dismiss: [id: number] }>()

const iconMap = {
  success: CheckCircle2,
  message: Info,
  warning: TriangleAlert,
  error: CircleAlert,
}
</script>

<template>
  <ToastRoot
    class="ui-toast"
    :class="`ui-toast--${item.tone}`"
    :open="true"
    :duration="item.duration"
    type="foreground"
    @update:open="open => !open && emit('dismiss', props.item.id)"
  >
    <component :is="iconMap[item.tone]" class="ui-toast__icon" :size="18" aria-hidden="true" />
    <div class="ui-toast__copy">
      <ToastTitle class="ui-toast__title">{{ item.message }}</ToastTitle>
      <ToastDescription v-if="item.description" class="ui-toast__description">
        {{ item.description }}
      </ToastDescription>
    </div>
    <ToastClose class="ui-toast__close" aria-label="关闭通知">
      <X :size="16" />
    </ToastClose>
  </ToastRoot>
</template>

<style>
.ui-toast {
  position: relative;
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: start;
  gap: 11px;
  width: min(360px, calc(100vw - 32px));
  min-height: 52px;
  box-sizing: border-box;
  padding: 14px;
  margin: 0;
  overflow: hidden;
  color: var(--ui-text);
  background: rgb(255 255 255 / 96%);
  border: 1px solid var(--ui-border);
  border-radius: var(--ui-radius-md);
  box-shadow: var(--ui-shadow-toast);
  backdrop-filter: blur(12px);
}
.ui-toast[data-state="open"] {
  animation: ui-toast-in 180ms var(--ui-ease);
}
.ui-toast[data-state="closed"] {
  animation: ui-toast-out 140ms var(--ui-ease);
}
.ui-toast[data-swipe="move"] {
  transform: translateX(var(--reka-toast-swipe-move-x));
}
.ui-toast[data-swipe="cancel"] {
  transform: translateX(0);
  transition: transform 180ms var(--ui-ease);
}
.ui-toast[data-swipe="end"] {
  animation: ui-toast-swipe-out 120ms ease-out;
}
.ui-toast__icon { margin-top: 1px; color: var(--ui-text-secondary); }
.ui-toast--success .ui-toast__icon { color: var(--ui-success); }
.ui-toast--warning .ui-toast__icon { color: var(--ui-warning); }
.ui-toast--error .ui-toast__icon { color: var(--ui-danger); }
.ui-toast__copy { min-width: 0; }
.ui-toast__title { font-size: 13px; font-weight: 500; line-height: 18px; }
.ui-toast__description { margin-top: 3px; font-size: 12px; line-height: 18px; color: var(--ui-text-secondary); }
.ui-toast__close {
  display: inline-flex;
  width: 26px;
  height: 26px;
  align-items: center;
  justify-content: center;
  margin: -4px -4px 0 0;
  color: var(--ui-text-tertiary);
  cursor: pointer;
  background: transparent;
  border: 0;
  border-radius: 6px;
}
.ui-toast__close:hover { color: var(--ui-text); background: var(--ui-bg-hover); }

@keyframes ui-toast-in {
  from { opacity: 0; transform: translateY(8px) scale(.98); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}
@keyframes ui-toast-out {
  from { opacity: 1; transform: translateY(0) scale(1); }
  to { opacity: 0; transform: translateY(6px) scale(.98); }
}
@keyframes ui-toast-swipe-out {
  from { transform: translateX(var(--reka-toast-swipe-end-x)); }
  to { transform: translateX(calc(100% + 24px)); }
}
@media (prefers-reduced-motion: reduce) {
  .ui-toast { animation: none !important; }
}
</style>
