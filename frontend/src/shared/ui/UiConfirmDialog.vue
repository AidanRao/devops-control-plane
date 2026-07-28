<script setup lang="ts">
import {
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogOverlay,
  AlertDialogPortal,
  AlertDialogRoot,
  AlertDialogTitle,
} from 'reka-ui'
import UiButton from './UiButton.vue'
import type { ConfirmTone } from '@/shared/lib/uiFeedback'

const props = withDefaults(defineProps<{
  open: boolean
  title: string
  description?: string
  confirmText?: string
  cancelText?: string
  tone?: ConfirmTone
  busy?: boolean
}>(), {
  description: '',
  confirmText: '确认',
  cancelText: '取消',
  tone: 'default',
  busy: false,
})

const emit = defineEmits<{
  'update:open': [value: boolean]
  'confirm': []
  'cancel': []
}>()

function cancel() {
  if (props.busy) return
  emit('cancel')
  emit('update:open', false)
}
</script>

<template>
  <AlertDialogRoot :open="open" @update:open="value => !value && cancel()">
    <AlertDialogPortal>
      <AlertDialogOverlay class="ui-overlay ui-confirm-overlay" />
      <AlertDialogContent
        class="ui-confirm"
        @escape-key-down="busy && $event.preventDefault()"
      >
        <AlertDialogTitle class="ui-confirm__title">{{ title }}</AlertDialogTitle>
        <AlertDialogDescription :class="description ? 'ui-confirm__description' : 'ui-sr-only'">
          {{ description || '确认操作' }}
        </AlertDialogDescription>
        <div v-if="$slots.default" class="ui-confirm__body"><slot /></div>
        <div class="ui-confirm__actions">
          <AlertDialogCancel as-child>
            <UiButton :disabled="busy">{{ cancelText }}</UiButton>
          </AlertDialogCancel>
          <UiButton
            :variant="tone === 'danger' ? 'danger' : 'primary'"
            :loading="busy"
            @click="emit('confirm')"
          >
            {{ confirmText }}
          </UiButton>
        </div>
      </AlertDialogContent>
    </AlertDialogPortal>
  </AlertDialogRoot>
</template>

<style src="./overlay.css"></style>
<style scoped>
.ui-confirm-overlay { z-index: var(--ui-z-confirm-overlay); }
.ui-confirm {
  position: fixed;
  z-index: var(--ui-z-confirm);
  top: 50%;
  left: 50%;
  width: min(440px, calc(100vw - 32px));
  box-sizing: border-box;
  padding: 24px;
  color: var(--ui-text);
  background: var(--ui-bg);
  border: 1px solid var(--ui-border);
  border-radius: var(--ui-radius-lg);
  box-shadow: var(--ui-shadow-popup);
  transform: translate(-50%, -50%);
}
.ui-confirm__title { margin: 0; font-size: 18px; font-weight: 600; line-height: 26px; letter-spacing: -.02em; }
.ui-confirm__description { margin: 8px 0 0; font-size: 13px; line-height: 20px; color: var(--ui-text-secondary); }
.ui-confirm__body { margin-top: 18px; }
.ui-confirm__actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 24px; }
</style>
