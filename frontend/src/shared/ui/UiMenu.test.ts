// @vitest-environment jsdom

import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'
import UiMenu from './UiMenu.vue'
import UiMenuItem from './UiMenuItem.vue'

function menuItems() {
  return [...document.body.querySelectorAll<HTMLElement>('[role="menuitem"]')]
}

afterEach(() => {
  document.body.innerHTML = ''
})

describe('UiMenu', () => {
  it('opens the menu from the default dots trigger and emits select', async () => {
    const onEdit = vi.fn()
    const onDelete = vi.fn()
    const wrapper = mount({
      components: { UiMenu, UiMenuItem },
      methods: { onEdit, onDelete },
      template: `
        <UiMenu>
          <UiMenuItem @select="onEdit">编辑</UiMenuItem>
          <UiMenuItem danger @select="onDelete">删除</UiMenuItem>
        </UiMenu>
      `,
    }, { attachTo: document.body })

    const trigger = wrapper.find('button.ui-menu-trigger')
    expect(trigger.exists()).toBe(true)
    expect(trigger.attributes('aria-label')).toBe('更多操作')
    expect(menuItems()).toHaveLength(0)

    await trigger.trigger('click')
    await nextTick()

    const items = menuItems()
    expect(items.map(item => item.textContent)).toEqual(['编辑', '删除'])
    expect(items[1].classList.contains('ui-menu-item--danger')).toBe(true)

    items[0].click()
    await nextTick()
    await new Promise(resolve => setTimeout(resolve))
    expect(onEdit).toHaveBeenCalledTimes(1)
    expect(onDelete).not.toHaveBeenCalled()
    expect(menuItems()).toHaveLength(0)
    wrapper.unmount()
  })

  it('does not emit select for disabled items', async () => {
    const onSelect = vi.fn()
    const wrapper = mount({
      components: { UiMenu, UiMenuItem },
      methods: { onSelect },
      template: `
        <UiMenu>
          <UiMenuItem disabled @select="onSelect">复制</UiMenuItem>
        </UiMenu>
      `,
    }, { attachTo: document.body })

    await wrapper.find('button.ui-menu-trigger').trigger('click')
    await nextTick()

    const item = menuItems()[0]
    expect(item.getAttribute('aria-disabled')).toBe('true')
    item.click()
    await nextTick()
    expect(onSelect).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('supports a custom trigger slot', async () => {
    const wrapper = mount({
      components: { UiMenu, UiMenuItem },
      template: `
        <UiMenu>
          <template #trigger><button class="custom-trigger">打开</button></template>
          <UiMenuItem>编辑</UiMenuItem>
        </UiMenu>
      `,
    }, { attachTo: document.body })

    expect(wrapper.find('button.ui-menu-trigger').exists()).toBe(false)
    await wrapper.find('button.custom-trigger').trigger('click')
    await nextTick()
    expect(menuItems()).toHaveLength(1)
    wrapper.unmount()
  })
})
