// @vitest-environment jsdom
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import UiResourceList from './UiResourceList.vue'

describe('UiResourceList', () => {
  it('provides a labelled list surface for compact resource rows', () => {
    const wrapper = mount(UiResourceList, {
      props: { label: '项目成员列表' },
      slots: {
        default: '<article role="listitem">成员</article>',
      },
    })

    expect(wrapper.attributes('role')).toBe('list')
    expect(wrapper.attributes('aria-label')).toBe('项目成员列表')
    expect(wrapper.get('[role="listitem"]').text()).toBe('成员')
  })
})
