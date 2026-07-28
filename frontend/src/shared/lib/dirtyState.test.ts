// @vitest-environment jsdom

import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, nextTick, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, describe, expect, it } from 'vitest'
import {
  clearDirtySources,
  dirtyState,
  installDirtyRouteGuard,
  useDirtySource,
} from './dirtyState'
import { settleActiveConfirm, uiFeedbackState } from './uiFeedback'

afterEach(() => {
  clearDirtySources()
  while (uiFeedbackState.activeConfirm.value) settleActiveConfirm(false)
})

describe('dirty state route guard', () => {
  it('blocks cancellation and only approves the current navigation attempt', async () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/', component: { template: '<div>home</div>' } },
        { path: '/next', component: { template: '<div>next</div>' } },
        { path: '/again', component: { template: '<div>again</div>' } },
      ],
    })
    installDirtyRouteGuard(router)
    await router.push('/')

    const active = ref(true)
    const dirty = ref(true)
    const wrapper = mount(defineComponent({
      setup() {
        useDirtySource(active, dirty, '测试表单')
        return () => null
      },
    }))
    await nextTick()
    expect(dirtyState.hasDirtyState.value).toBe(true)

    const cancelledNavigation = router.push('/next')
    await flushPromises()
    expect(uiFeedbackState.activeConfirm.value?.title).toBe('放弃未保存的修改？')
    settleActiveConfirm(false)
    await cancelledNavigation
    expect(router.currentRoute.value.path).toBe('/')

    const approvedNavigation = router.push('/next')
    await flushPromises()
    settleActiveConfirm(true)
    await approvedNavigation
    expect(router.currentRoute.value.path).toBe('/next')

    const followingNavigation = router.push('/again')
    await flushPromises()
    expect(uiFeedbackState.activeConfirm.value?.title).toBe('放弃未保存的修改？')
    settleActiveConfirm(false)
    await followingNavigation
    expect(router.currentRoute.value.path).toBe('/next')

    wrapper.unmount()
  })
})
