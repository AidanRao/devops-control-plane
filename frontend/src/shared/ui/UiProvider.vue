<script setup lang="ts">
import { computed } from 'vue'
import { ConfigProvider, ToastProvider, ToastViewport } from 'reka-ui'
import UiConfirmDialog from './UiConfirmDialog.vue'
import UiToast from './UiToast.vue'
import {
  dismissToast,
  settleActiveConfirm,
  uiFeedbackState,
} from '@/shared/lib/uiFeedback'

const activeConfirm = computed(() => uiFeedbackState.activeConfirm.value)
</script>

<template>
  <ConfigProvider locale="zh-CN">
    <ToastProvider label="通知" :duration="4000" swipe-direction="right">
      <slot />
      <UiToast
        v-for="item in uiFeedbackState.toastItems"
        :key="item.id"
        :item="item"
        @dismiss="dismissToast"
      />
      <ToastViewport class="ui-toast-viewport" />
    </ToastProvider>
    <UiConfirmDialog
      v-if="activeConfirm"
      :open="true"
      :title="activeConfirm.title"
      :description="activeConfirm.description"
      :confirm-text="activeConfirm.confirmText"
      :cancel-text="activeConfirm.cancelText"
      :tone="activeConfirm.tone"
      :busy="uiFeedbackState.confirmBusy.value"
      @confirm="settleActiveConfirm(true)"
      @cancel="settleActiveConfirm(false)"
    />
  </ConfigProvider>
</template>

<style>
.ui-toast-viewport {
  position: fixed;
  z-index: var(--ui-z-toast);
  right: 20px;
  bottom: 20px;
  display: flex;
  width: min(360px, calc(100vw - 32px));
  max-height: calc(100dvh - 40px);
  flex-direction: column;
  gap: 10px;
  padding: 0;
  margin: 0;
  list-style: none;
  outline: none;
}
@media (max-width: 640px) {
  .ui-toast-viewport { right: 50%; bottom: 16px; transform: translateX(50%); }
}
</style>

