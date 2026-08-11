// @vitest-environment jsdom

import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'
import DeliveryAuthorPopover from './DeliveryAuthorPopover.vue'

class ResizeObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
}

vi.stubGlobal('ResizeObserver', ResizeObserverMock)

const metadata = {
  github_user: {
    login: 'AidanRao',
    avatar_url: 'https://avatars.example/AidanRao.png',
    profile_url: 'https://github.com/AidanRao',
  },
  commit_author: {
    name: 'Aidan Rao',
    email: '154238818+AidanRao@users.noreply.github.com',
    username: 'AidanRao',
  },
}

afterEach(() => {
  document.body.innerHTML = ''
})

describe('DeliveryAuthorPopover', () => {
  it('opens from the avatar without triggering the delivery row', async () => {
    const onRowClick = vi.fn()
    const wrapper = mount({
      components: { DeliveryAuthorPopover },
      setup: () => ({ metadata, onRowClick }),
      template: `
        <div @click="onRowClick">
          <DeliveryAuthorPopover :metadata="metadata" />
        </div>
      `,
    }, { attachTo: document.body })

    await wrapper.find('button.delivery-author-trigger').trigger('click')
    await nextTick()

    expect(onRowClick).not.toHaveBeenCalled()
    const popover = document.body.querySelector('.delivery-author-popover')
    expect(popover).not.toBeNull()
    expect(popover?.textContent).toContain('Commit Author')
    expect(popover?.textContent).toContain('Aidan Rao')
    expect(popover?.textContent).toContain(metadata.commit_author.email)
    expect(popover?.textContent).toContain('GitHub User')

    const profileLink = popover?.querySelector<HTMLAnchorElement>('a')
    expect(profileLink?.textContent?.trim()).toBe('AidanRao')
    expect(profileLink?.getAttribute('href')).toBe('https://github.com/AidanRao')
    expect(profileLink?.getAttribute('target')).toBe('_blank')
    wrapper.unmount()
  })

  it('falls back to initials and the available commit identity', async () => {
    const wrapper = mount(DeliveryAuthorPopover, {
      props: {
        metadata: {
          github_user: { login: 'octocat', avatar_url: '', profile_url: '' },
          commit_author: { name: '', email: '', username: 'commit-user' },
        },
      },
    })

    expect(wrapper.find('.delivery-author-avatar__fallback').text()).toBe('OC')
    expect(wrapper.find('img').exists()).toBe(false)
    await wrapper.find('button.delivery-author-trigger').trigger('click')
    await nextTick()
    expect(document.body.querySelector('.delivery-author-popover')?.textContent)
      .toContain('commit-user')
    wrapper.unmount()
  })
})
