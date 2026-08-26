// @vitest-environment jsdom

import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ImageRegistryContextSwitcher from './ImageRegistryContextSwitcher.vue'

const popoverStub = {
  template: '<div><slot name="trigger" /><slot /></div>',
}

function mountSwitcher(clearableCurrent: boolean) {
  return mount(ImageRegistryContextSwitcher, {
    props: {
      label: '切换镜像仓库',
      currentId: 'repository-1',
      items: [
        { id: 'repository-1', name: 'API' },
        { id: 'repository-2', name: 'Worker' },
      ],
      placeholder: '镜像仓库',
      searchPlaceholder: '搜索镜像仓库...',
      emptyText: '暂无仓库',
      clearableCurrent,
    },
    global: {
      stubs: {
        UiPopover: popoverStub,
        UiSkeleton: true,
      },
    },
  })
}

describe('ImageRegistryContextSwitcher current option', () => {
  it('keeps navigation separate from the compact parent control', async () => {
    const wrapper = mountSwitcher(true)
    const current = wrapper.get('.image-registry-context-option.is-selected')
    const clear = current.get('.image-registry-context-option-clear')

    expect(current.classes()).toContain('is-clearable')
    expect(clear.find('.selected-check').exists()).toBe(true)
    expect(clear.find('.selected-remove').exists()).toBe(true)

    await current.get('.image-registry-context-option-target').trigger('click')
    expect(wrapper.emitted('select')).toEqual([['repository-1']])
    expect(wrapper.emitted('clear')).toBeUndefined()

    await clear.trigger('click')
    expect(wrapper.emitted('clear')).toHaveLength(1)
  })

  it('keeps non-clearable selected sources as a plain checkmark', () => {
    const current = mountSwitcher(false).get('.image-registry-context-option.is-selected')

    expect(current.find('.image-registry-context-option-clear').exists()).toBe(false)
    expect(current.find('.image-registry-context-option-check').exists()).toBe(true)
  })
})
