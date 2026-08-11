// @vitest-environment jsdom

import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import Sidebar from './Sidebar.vue'

const { fetchCurrentUser } = vi.hoisted(() => ({
  fetchCurrentUser: vi.fn(),
}))

vi.mock('@/entities/user', () => ({
  fetchCurrentUser,
}))

const currentUser = {
  id: 'user-1',
  sso_user_id: 'sso-1',
  username: 'Aidan Rao',
  email: 'aidan@example.com',
  avatar_url: 'https://example.com/avatar.png',
}

async function mountSidebar() {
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
  await flushPromises()
  return wrapper
}

describe('Sidebar documentation navigation', () => {
  beforeEach(() => {
    fetchCurrentUser.mockReset()
    fetchCurrentUser.mockResolvedValue(currentUser)
  })

  it('renders the documentation entry as a regular link with an icon', async () => {
    const wrapper = await mountSidebar()

    const documentationLink = wrapper.get('a.sidebar-nav-item[href="/docs/"]')

    expect(documentationLink.text()).toBe('文档')
    expect(documentationLink.attributes('aria-label')).toBe('文档')
    expect(documentationLink.find('svg').classes()).toContain('lucide-book-open')
    expect(documentationLink.attributes('target')).toBeUndefined()
  })

  it('shows the current user above the sidebar toggle and hides details when collapsed', async () => {
    const wrapper = await mountSidebar()
    const footer = wrapper.get('.sidebar-footer')

    expect(fetchCurrentUser).toHaveBeenCalledOnce()
    expect(footer.find('.sidebar-user').text()).toContain('Aidan Rao')
    expect(footer.find('.sidebar-user').text()).toContain('aidan@example.com')
    expect(footer.find('.sidebar-user img').attributes('src')).toBe(currentUser.avatar_url)
    expect(footer.element.firstElementChild?.classList).toContain('sidebar-user')
    expect(footer.element.lastElementChild?.classList).toContain('sidebar-toggle')

    await footer.get('button.sidebar-toggle').trigger('click')

    expect(wrapper.get('aside').classes()).toContain('sidebar-collapsed')
    expect(wrapper.find('.sidebar-user-avatar').exists()).toBe(true)
    expect(wrapper.find('.sidebar-user-details').exists()).toBe(false)
  })

  it('uses a text avatar and truthful fallbacks when optional profile fields are absent', async () => {
    fetchCurrentUser.mockResolvedValue({
      ...currentUser,
      username: null,
      email: null,
      avatar_url: null,
    })

    const wrapper = await mountSidebar()

    expect(wrapper.get('.sidebar-user-avatar-fallback').text()).toBe('S')
    expect(wrapper.get('.sidebar-user-details strong').text()).toBe('sso-1')
    expect(wrapper.get('.sidebar-user-details small').text()).toBe('未提供邮箱')
  })
})
