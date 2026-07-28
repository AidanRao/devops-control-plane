// @vitest-environment jsdom

import { mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { describe, expect, it } from 'vitest'

import Sidebar from './Sidebar.vue'

describe('Sidebar documentation navigation', () => {
  it('renders the documentation entry as a regular link with an icon', async () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/', component: { template: '<div />' } },
        { path: '/:pathMatch(.*)*', component: { template: '<div />' } },
      ],
    })
    await router.push('/')
    await router.isReady()

    const wrapper = mount(Sidebar, {
      global: {
        plugins: [router],
      },
    })

    const documentationLink = wrapper.get('a.sidebar-nav-item[href="/docs/"]')

    expect(documentationLink.text()).toBe('文档')
    expect(documentationLink.attributes('aria-label')).toBe('文档')
    expect(documentationLink.find('svg').classes()).toContain('lucide-book-open')
    expect(documentationLink.attributes('target')).toBeUndefined()
  })
})
