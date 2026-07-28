// @vitest-environment jsdom

import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { afterEach, describe, expect, it } from 'vitest'
import UiModal from './UiModal.vue'

afterEach(() => {
  document.body.innerHTML = ''
})

describe('UiModal', () => {
  it('renders through a portal and emits the default confirm action', async () => {
    const wrapper = mount(UiModal, {
      attachTo: document.body,
      props: {
        open: true,
        title: '创建部署',
        description: '选择目标环境',
        confirmText: '创建',
      },
      slots: { default: '<div>表单内容</div>' },
    })
    await nextTick()

    expect(document.body.textContent).toContain('创建部署')
    expect(document.body.textContent).toContain('表单内容')
    const buttons = [...document.body.querySelectorAll('button')]
    const confirmButton = buttons.find(button => button.textContent?.includes('创建'))
    confirmButton?.click()
    expect(wrapper.emitted('confirm')).toHaveLength(1)
    wrapper.unmount()
  })

  it('does not expose a footer for a read-only modal', async () => {
    const wrapper = mount(UiModal, {
      attachTo: document.body,
      props: { open: true, title: '资源监控' },
      slots: { default: '<div>Charts</div>' },
    })
    await nextTick()

    expect(document.body.querySelector('.ui-surface__footer')).toBeNull()
    wrapper.unmount()
  })
})

