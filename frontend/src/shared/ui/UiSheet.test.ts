// @vitest-environment jsdom

import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { afterEach, describe, expect, it } from 'vitest'
import { DialogContent } from 'reka-ui'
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

  it('keeps the sheet open while interacting with a teleported Element Plus popup', async () => {
    const wrapper = mount(UiSheet, {
      attachTo: document.body,
      props: {
        open: true,
        title: '编辑服务',
      },
      slots: { default: '<div>编辑表单</div>' },
    })
    await nextTick()

    const popper = document.createElement('div')
    popper.className = 'el-popper'
    const option = document.createElement('button')
    option.textContent = 'Branch in'
    popper.appendChild(option)
    document.body.appendChild(popper)

    const originalEvent = new MouseEvent('pointerdown', { bubbles: true })
    option.dispatchEvent(originalEvent)
    const outsideEvent = new CustomEvent('interactOutside', {
      cancelable: true,
      detail: { originalEvent },
    })
    wrapper.findComponent(DialogContent).vm.$emit('interactOutside', outsideEvent)
    await nextTick()

    expect(outsideEvent.defaultPrevented).toBe(true)
    expect(wrapper.emitted('update:open')).toBeUndefined()
    expect(document.body.querySelector('[role="dialog"]')).not.toBeNull()
    wrapper.unmount()
  })
})
