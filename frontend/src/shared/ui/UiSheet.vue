<script setup lang="ts">
import { computed, nextTick, useSlots, watch } from 'vue'
import {
  DialogContent,
  DialogDescription,
  DialogOverlay,
  DialogPortal,
  DialogRoot,
  DialogTitle,
  type FocusOutsideEvent,
  type PointerDownOutsideEvent,
} from 'reka-ui'
import { X } from 'lucide-vue-next'
import UiButton from './UiButton.vue'
import { confirmDiscardChanges, useDirtySource } from '@/shared/lib/dirtyState'

const props = withDefaults(defineProps<{
  open: boolean
  title: string
  description?: string
  size?: 'md' | 'lg'
  busy?: boolean
  dirty?: boolean
  confirmText?: string
  confirmDisabled?: boolean
  formId?: string
}>(), {
  description: '',
  size: 'md',
  busy: false,
  dirty: false,
  confirmText: '',
  confirmDisabled: false,
  formId: undefined,
})

const emit = defineEmits<{
  'update:open': [value: boolean]
  'confirm': []
  'cancel': []
  'opened': []
  'closed': []
}>()

const slots = useSlots()
const hasFooter = computed(() => Boolean(props.confirmText || slots.footer))
useDirtySource(() => props.open, () => props.dirty, () => props.title)

async function requestClose() {
  if (props.busy) return
  if (props.dirty && !(await confirmDiscardChanges())) return
  emit('cancel')
  emit('update:open', false)
}

function handleOpenChange(value: boolean) {
  if (value) emit('update:open', true)
  else void requestClose()
}

function handleInteractOutside(event: FocusOutsideEvent | PointerDownOutsideEvent) {
  const target = event.detail.originalEvent.target
  const isElementPlusPopup = target instanceof Element && Boolean(target.closest('.el-popper'))
  if (props.busy || isElementPlusPopup) event.preventDefault()
}

watch(() => props.open, async (open) => {
  if (open) {
    await nextTick()
    emit('opened')
  } else {
    emit('closed')
  }
})
</script>

<template>
  <DialogRoot :open="open" @update:open="handleOpenChange">
    <DialogPortal>
      <DialogOverlay class="ui-overlay" />
      <DialogContent
        class="ui-surface ui-sheet"
        :class="`ui-sheet--${size}`"
        @escape-key-down="busy && $event.preventDefault()"
        @interact-outside="handleInteractOutside"
      >
        <header class="ui-surface__header">
          <div class="ui-surface__heading">
            <DialogTitle class="ui-surface__title">{{ title }}</DialogTitle>
            <DialogDescription :class="description ? 'ui-surface__description' : 'ui-sr-only'">
              {{ description || '编辑面板内容' }}
            </DialogDescription>
          </div>
          <button class="ui-surface__close" type="button" :disabled="busy" aria-label="关闭" @click="requestClose">
            <X :size="18" />
          </button>
        </header>
        <div class="ui-surface__body"><slot /></div>
        <footer v-if="hasFooter" class="ui-surface__footer">
          <slot name="footer">
            <div class="ui-surface__footer-leading"><slot name="footer-leading" /></div>
            <div class="ui-surface__actions">
              <UiButton :disabled="busy" @click="requestClose">取消</UiButton>
              <UiButton
                variant="primary"
                :type="formId ? 'submit' : 'button'"
                :form="formId"
                :loading="busy"
                :disabled="confirmDisabled"
                @click="!formId && emit('confirm')"
              >
                {{ confirmText }}
              </UiButton>
            </div>
          </slot>
        </footer>
      </DialogContent>
    </DialogPortal>
  </DialogRoot>
</template>

<style src="./overlay.css"></style>
<style scoped>
.ui-sheet {
  inset: 0 0 0 auto;
  height: 100dvh;
  border-left: 1px solid var(--ui-border);
  animation: ui-sheet-in var(--ui-duration-normal) var(--ui-ease);
}
.ui-sheet--md { width: min(560px, 100vw); }
.ui-sheet--lg { width: min(720px, 100vw); }
@keyframes ui-sheet-in { from { transform: translateX(24px); opacity: .6; } to { transform: translateX(0); opacity: 1; } }
@media (max-width: 719px) {
  .ui-sheet { width: 100vw; border-left: 0; }
}
</style>
