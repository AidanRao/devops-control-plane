// @vitest-environment jsdom

import { flushPromises, mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import Sidebar from './Sidebar.vue'

const { clearCurrentUserSession, fetchCurrentUser, fetchSsoLogoutConfiguration } = vi.hoisted(() => ({
  clearCurrentUserSession: vi.fn(),
  fetchCurrentUser: vi.fn(),
  fetchSsoLogoutConfiguration: vi.fn(),
}))

vi.mock('@/entities/user', () => ({
  clearCurrentUserSession,
  fetchCurrentUser,
  fetchSsoLogoutConfiguration,
}))

class ResizeObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
}

vi.stubGlobal('ResizeObserver', ResizeObserverMock)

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
    attachTo: document.body,
    global: {
      plugins: [router],
    },
  })
  await flushPromises()
  return wrapper
}

describe('Sidebar documentation navigation', () => {
  beforeEach(() => {
    clearCurrentUserSession.mockReset()
    fetchCurrentUser.mockReset()
    fetchSsoLogoutConfiguration.mockReset()
    clearCurrentUserSession.mockResolvedValue(undefined)
    fetchCurrentUser.mockResolvedValue(currentUser)
    fetchSsoLogoutConfiguration.mockResolvedValue({
      logout_url: 'https://sso.example.com/api/auth/logout',
      redirect_url: 'https://console.example.com/',
    })
  })

  afterEach(() => {
    document.body.innerHTML = ''
    vi.restoreAllMocks()
  })

  it('moves documentation into the account popover with the requested compact actions', async () => {
    const wrapper = await mountSidebar()

    expect(wrapper.find('a.sidebar-nav-item[href="/docs/"]').exists()).toBe(false)

    await wrapper.get('button.sidebar-user').trigger('click')
    await nextTick()

    const popover = document.body.querySelector('.sidebar-account-popover')
    const documentationLink = popover?.querySelector<HTMLAnchorElement>('a[href="/docs/"]')
    const settingsButton = popover?.querySelector<HTMLButtonElement>(
      'button.sidebar-account-popover__settings',
    )

    expect(popover).not.toBeNull()
    expect(popover?.textContent).toContain('Aidan Rao')
    expect(popover?.textContent).toContain('aidan@example.com')
    expect(documentationLink?.textContent?.trim()).toBe('文档')
    expect(documentationLink?.querySelector('svg')?.classList).toContain('lucide-book-open')
    expect(popover?.textContent).toContain('退出登录')
    expect(settingsButton?.disabled).toBe(true)
    expect(popover?.querySelector('.ui-popover-arrow')).toBeNull()
    expect(popover?.textContent).not.toContain('Upgrade to Pro')
    expect(popover?.textContent).not.toContain('All systems normal')

    wrapper.unmount()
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
    wrapper.unmount()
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
    wrapper.unmount()
  })

  it('clears the local session and submits the SSO logout form', async () => {
    const submit = vi.spyOn(HTMLFormElement.prototype, 'submit').mockImplementation(() => {})
    const wrapper = await mountSidebar()

    await wrapper.get('button.sidebar-user').trigger('click')
    await nextTick()

    const logoutButton = Array.from(
      document.body.querySelectorAll<HTMLButtonElement>('.sidebar-account-popover button'),
    ).find((button) => button.textContent?.includes('退出登录'))
    logoutButton?.click()
    await flushPromises()

    expect(clearCurrentUserSession).toHaveBeenCalledOnce()
    expect(fetchSsoLogoutConfiguration).toHaveBeenCalledOnce()
    expect(submit).toHaveBeenCalledOnce()
    expect(document.body.querySelector<HTMLFormElement>('form')?.action).toBe(
      'https://sso.example.com/api/auth/logout?redirect=https%3A%2F%2Fconsole.example.com%2F',
    )

    wrapper.unmount()
  })
})
