// @vitest-environment jsdom

import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { afterEach, describe, expect, it } from 'vitest'
import { dismissToast, notify, uiFeedbackState } from '@/shared/lib/uiFeedback'
import UiProvider from './UiProvider.vue'

afterEach(() => {
  for (const item of [...uiFeedbackState.toastItems]) dismissToast(item.id)
  document.body.innerHTML = ''
})

describe('UiProvider', () => {
  it('renders toast feedback through the global viewport', async () => {
    const wrapper = mount(UiProvider, {
      attachTo: document.body,
      slots: { default: '<main>应用内容</main>' },
    })

    notify.error('部署失败', { description: '请查看日志。', duration: 60_000 })
    await nextTick()

    expect(document.body.textContent).toContain('部署失败')
    expect(document.body.textContent).toContain('请查看日志。')
    expect(document.body.querySelector('.ui-toast-viewport')).not.toBeNull()
    const toast = document.body.querySelector<HTMLElement>('.ui-toast')
    expect(toast).not.toBeNull()
    wrapper.unmount()
  })
})
