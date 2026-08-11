// @vitest-environment jsdom

import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import UiSkeleton from './UiSkeleton.vue'

describe('UiSkeleton', () => {
  it('renders decorative shimmer lines with explicit dimensions', () => {
    const wrapper = mount(UiSkeleton, {
      props: { lines: 3, width: '80%', height: '18px' },
    })

    expect(wrapper.attributes('aria-hidden')).toBe('true')
    expect(wrapper.findAll('.ui-skeleton')).toHaveLength(3)
    expect(wrapper.findAll('.ui-skeleton')[0].attributes('style')).toContain('width: 80%')
    expect(wrapper.findAll('.ui-skeleton')[2].attributes('style')).toContain('width: 72%')
    expect(wrapper.findAll('.ui-skeleton')[0].attributes('style')).toContain('height: 18px')
  })
})
