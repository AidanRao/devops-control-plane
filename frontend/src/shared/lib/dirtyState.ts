import { computed, onBeforeUnmount, reactive, watch, type MaybeRefOrGetter, toValue } from 'vue'
import type { Router } from 'vue-router'
import { confirm } from './uiFeedback'

interface DirtySource {
  label: string
}

const sources = reactive(new Map<symbol, DirtySource>())
const hasDirtyState = computed(() => sources.size > 0)
const guardedRouters = new WeakSet<Router>()

export function useDirtySource(
  active: MaybeRefOrGetter<boolean>,
  dirty: MaybeRefOrGetter<boolean>,
  label: MaybeRefOrGetter<string>,
) {
  const key = Symbol('dirty-source')

  const sync = () => {
    if (toValue(active) && toValue(dirty)) {
      sources.set(key, { label: toValue(label) })
    } else {
      sources.delete(key)
    }
  }

  watch([() => toValue(active), () => toValue(dirty), () => toValue(label)], sync, { immediate: true })
  onBeforeUnmount(() => sources.delete(key))
}

export async function confirmDiscardChanges() {
  if (!hasDirtyState.value) return true
  return confirm({
    title: '放弃未保存的修改？',
    description: '离开后，本次尚未保存的修改将会丢失。',
    confirmText: '放弃修改',
    cancelText: '继续编辑',
    tone: 'danger',
  })
}

export function clearDirtySources() {
  sources.clear()
}

export function installDirtyRouteGuard(router: Router) {
  if (guardedRouters.has(router)) return
  guardedRouters.add(router)

  router.beforeEach(async () => {
    if (!hasDirtyState.value) return true
    const allowed = await confirmDiscardChanges()
    if (!allowed) return false
    return true
  })
}

export const dirtyState = {
  hasDirtyState,
}
