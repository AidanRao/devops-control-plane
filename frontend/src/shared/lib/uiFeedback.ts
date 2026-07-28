import { computed, shallowReactive, shallowRef } from 'vue'

export type ToastTone = 'success' | 'message' | 'warning' | 'error'

export interface ToastOptions {
  description?: string
  duration?: number
}

export interface ToastItem extends ToastOptions {
  id: number
  message: string
  tone: ToastTone
  duration: number
}

export type ConfirmTone = 'default' | 'danger' | 'warning'

export interface ConfirmOptions {
  title: string
  description?: string
  confirmText?: string
  cancelText?: string
  tone?: ConfirmTone
}

interface ConfirmRequest extends Required<Pick<ConfirmOptions, 'title' | 'confirmText' | 'cancelText' | 'tone'>> {
  id: number
  description?: string
  resolve: (confirmed: boolean) => void
}

let feedbackId = 0
const toastItems = shallowReactive<ToastItem[]>([])
const confirmQueue = shallowReactive<ConfirmRequest[]>([])
const activeConfirm = computed(() => confirmQueue[0] ?? null)
const confirmBusy = shallowRef(false)

const defaultDurations: Record<ToastTone, number> = {
  success: 4000,
  message: 4000,
  warning: 6000,
  error: 6000,
}

function publishToast(tone: ToastTone, message: string, options: ToastOptions = {}) {
  const item: ToastItem = {
    id: ++feedbackId,
    tone,
    message,
    description: options.description,
    duration: options.duration ?? defaultDurations[tone],
  }
  toastItems.push(item)
  while (toastItems.length > 3) toastItems.shift()
  return item.id
}

export const notify = {
  success: (message: string, options?: ToastOptions) => publishToast('success', message, options),
  message: (message: string, options?: ToastOptions) => publishToast('message', message, options),
  info: (message: string, options?: ToastOptions) => publishToast('message', message, options),
  warning: (message: string, options?: ToastOptions) => publishToast('warning', message, options),
  error: (message: string, options?: ToastOptions) => publishToast('error', message, options),
}

export function dismissToast(id: number) {
  const index = toastItems.findIndex(item => item.id === id)
  if (index >= 0) toastItems.splice(index, 1)
}

export function confirm(options: ConfirmOptions): Promise<boolean> {
  return new Promise(resolve => {
    confirmQueue.push({
      id: ++feedbackId,
      title: options.title,
      description: options.description,
      confirmText: options.confirmText ?? '确认',
      cancelText: options.cancelText ?? '取消',
      tone: options.tone ?? 'default',
      resolve,
    })
  })
}

export function settleActiveConfirm(confirmed: boolean) {
  if (confirmBusy.value) return
  const request = confirmQueue.shift()
  request?.resolve(confirmed)
}

export const uiFeedbackState = {
  toastItems,
  activeConfirm,
  confirmBusy,
}

