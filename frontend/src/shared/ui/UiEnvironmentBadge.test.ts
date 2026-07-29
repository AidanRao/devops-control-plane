// @vitest-environment jsdom

import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import UiEnvironmentBadge from './UiEnvironmentBadge.vue'

describe('UiEnvironmentBadge', () => {
  it('keeps the environment icon and name inside one badge', () => {
    const wrapper = mount(UiEnvironmentBadge, {
      props: { name: 'production' },
    })

    expect(wrapper.classes()).toContain('ui-environment-badge--production')
    expect(wrapper.find('.lucide-circle-arrow-up').exists()).toBe(true)
    expect(wrapper.text()).toBe('production')
  })

  it('uses the preview environment icon for non-production environments', () => {
    const wrapper = mount(UiEnvironmentBadge, {
      props: { name: 'preview' },
    })

    expect(wrapper.find('svg').exists()).toBe(true)
    expect(wrapper.text()).toBe('preview')
  })

  it('highlights the environment for the currently running deployment', () => {
    const wrapper = mount(UiEnvironmentBadge, {
      props: { name: 'production', current: true },
    })

    expect(wrapper.classes()).toContain('ui-environment-badge--current')
    expect(wrapper.attributes('data-current-deployment')).toBe('true')
    expect(wrapper.attributes('aria-label')).toBe('production, current deployment')
    expect(wrapper.attributes('title')).toBe('Currently running in production')
  })
})
