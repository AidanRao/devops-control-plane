// @vitest-environment jsdom

import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { afterEach, describe, expect, it } from 'vitest'
import UiConfirmDialog from './UiConfirmDialog.vue'

afterEach(() => {
  document.body.innerHTML = ''
})

describe('UiConfirmDialog', () => {
  it('emits one cancellation when the cancel action closes the dialog', async () => {
    const wrapper = mount(UiConfirmDialog, {
      attachTo: document.body,
      props: {
        open: true,
        title: '删除服务？',
        description: '该操作无法撤销。',
      },
    })
    await nextTick()

    const cancelButton = [...document.body.querySelectorAll('button')]
      .find(button => button.textContent?.includes('取消'))
    cancelButton?.click()
    await nextTick()

    expect(wrapper.emitted('cancel')).toHaveLength(1)
    expect(wrapper.emitted('update:open')).toEqual([[false]])
    wrapper.unmount()
  })

  it('locks cancellation while an asynchronous action is busy', async () => {
    const wrapper = mount(UiConfirmDialog, {
      attachTo: document.body,
      props: {
        open: true,
        title: '删除服务？',
        busy: true,
      },
    })
    await nextTick()

    const cancelButton = [...document.body.querySelectorAll('button')]
      .find(button => button.textContent?.includes('取消'))
    expect(cancelButton?.disabled).toBe(true)
    wrapper.unmount()
  })
})
