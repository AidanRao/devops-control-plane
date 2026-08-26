// @vitest-environment jsdom

import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ServiceContextSwitcher from './ServiceContextSwitcher.vue'

const popoverStub = {
  template: '<div><slot name="trigger" /><slot /></div>',
}

function mountSwitcher(footerDisabled = false) {
  return mount(ServiceContextSwitcher, {
    props: {
      label: 'api',
      currentId: 'service-1',
      items: [
        { id: 'service-1', name: 'api' },
        { id: 'service-2', name: 'worker' },
      ],
      searchPlaceholder: 'Find Service...',
      emptyText: 'No services found',
      footerLabel: 'Create Service',
      footerDisabled,
    },
    global: {
      stubs: { UiPopover: popoverStub },
    },
  })
}

describe('ServiceContextSwitcher', () => {
  it('filters options case-insensitively', async () => {
    const wrapper = mountSwitcher()
    await wrapper.get('input[type="search"]').setValue('WORK')

    const options = wrapper.findAll('.service-context-option')
    expect(options).toHaveLength(1)
    expect(options[0].text()).toContain('worker')
  })

  it('keeps navigation and the compact clear button as separate click targets', async () => {
    const wrapper = mountSwitcher()
    const options = wrapper.findAll('.service-context-option')

    expect(options[0].get('.service-context-option-clear').attributes('aria-label'))
      .toBe('返回上一级')
    expect(options[0].find('.selected-check').exists()).toBe(true)
    expect(options[0].find('.selected-remove').exists()).toBe(true)

    await options[0].get('.service-context-option-target').trigger('click')
    expect(wrapper.emitted('select')).toEqual([['service-1']])
    expect(wrapper.emitted('clear')).toBeUndefined()

    await options[0].get('.service-context-option-clear').trigger('click')
    expect(wrapper.emitted('clear')).toHaveLength(1)

    await options[1].get('.service-context-option-target').trigger('click')
    expect(wrapper.emitted('select')).toEqual([['service-1'], ['service-2']])
  })

  it('keeps Create Service visible but disabled for read-only users', async () => {
    const wrapper = mountSwitcher(true)
    const footer = wrapper.get('.service-context-footer')

    expect(footer.attributes('disabled')).toBeDefined()
    await footer.trigger('click')
    expect(wrapper.emitted('footer')).toBeUndefined()
  })
})
