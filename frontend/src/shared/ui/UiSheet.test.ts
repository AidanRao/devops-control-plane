// @vitest-environment jsdom

import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { afterEach, describe, expect, it } from 'vitest'
import UiSheet from './UiSheet.vue'

afterEach(() => {
  document.body.innerHTML = ''
})

describe('UiSheet', () => {
  it('renders a scrollable body, fixed footer and default actions', async () => {
    const wrapper = mount(UiSheet, {
      attachTo: document.body,
      props: {
        open: true,
        title: '编辑服务',
        confirmText: '保存',
      },
      slots: { default: '<div>编辑表单</div>' },
    })
    await nextTick()

    expect(document.body.querySelector('.ui-surface__body')?.textContent).toContain('编辑表单')
    expect(document.body.querySelector('.ui-surface__footer')).not.toBeNull()

    const confirmButton = [...document.body.querySelectorAll('button')]
      .find(button => button.textContent?.includes('保存'))
    confirmButton?.click()
    expect(wrapper.emitted('confirm')).toHaveLength(1)
    wrapper.unmount()
  })
})
