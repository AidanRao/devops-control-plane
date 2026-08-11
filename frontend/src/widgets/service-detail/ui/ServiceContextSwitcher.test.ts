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

  it('emits clear for the selected item and select for another item', async () => {
    const wrapper = mountSwitcher()
    const options = wrapper.findAll('.service-context-option')

    await options[0].trigger('click')
    expect(wrapper.emitted('clear')).toHaveLength(1)

    await options[1].trigger('click')
    expect(wrapper.emitted('select')).toEqual([['service-2']])
  })

  it('keeps Create Service visible but disabled for read-only users', async () => {
    const wrapper = mountSwitcher(true)
    const footer = wrapper.get('.service-context-footer')

    expect(footer.attributes('disabled')).toBeDefined()
    await footer.trigger('click')
    expect(wrapper.emitted('footer')).toBeUndefined()
  })
})
