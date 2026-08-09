// @vitest-environment jsdom

import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const { fetchRollbackPreview } = vi.hoisted(() => ({
  fetchRollbackPreview: vi.fn(),
}))

vi.mock('@/entities/delivery', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/entities/delivery')>()
  return {
    ...actual,
    fetchRollbackPreview,
  }
})

import type { DeliveryRecord, RollbackPreview } from '@/entities/delivery'
import DeliveryRollbackModal from './DeliveryRollbackModal.vue'

const target = {
  id: 'target-1',
} as DeliveryRecord

const longCommitMessage = 'Merge pull request #2 from AidanRao/AidanRao-patch-2 '.repeat(8)

const preview: RollbackPreview = {
  allowed: true,
  disabled_reason: '',
  validation_pending: true,
  environment: 'production',
  current: {
    id: 'current-1',
    environment: 'production',
    source: {
      type: 'git',
      reference_type: 'branch',
      branch: 'feature/current-deployment-with-a-long-branch-name',
      commit_sha: '10368ee1234567890',
      message: longCommitMessage,
      github_metadata: { github_user: { login: '', avatar_url: '', profile_url: '' }, commit_author: { name: '', email: '', username: '' } },
    },
    image_repository: 'registry.example/test-project-1',
    image_tag: '11-10368ee',
    image_digest: 'sha256:current',
    deployed_at: '2026-07-30T06:40:13Z',
  },
  target: {
    id: 'target-1',
    environment: 'production',
    source: {
      type: 'git',
      reference_type: 'branch',
      branch: 'main',
      commit_sha: '6f49e571234567890',
      message: 'Add logging for data retrieval in main.py',
      github_metadata: { github_user: { login: '', avatar_url: '', profile_url: '' }, commit_author: { name: '', email: '', username: '' } },
    },
    image_repository: 'registry.example/test-project-1',
    image_tag: '8-6f49e57',
    image_digest: 'sha256:target',
    deployed_at: '2026-07-30T06:26:05Z',
  },
}

beforeEach(() => {
  fetchRollbackPreview.mockReset()
  fetchRollbackPreview.mockResolvedValue(preview)
})

afterEach(() => {
  document.body.innerHTML = ''
})

describe('DeliveryRollbackModal', () => {
  it('keeps Git icons fixed and links both releases to GitHub', async () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{
        path: '/',
        name: 'home',
        component: { template: '<div />' },
      }],
    })
    await router.push('/')
    await router.isReady()

    const wrapper = mount(DeliveryRollbackModal, {
      attachTo: document.body,
      props: {
        open: false,
        target,
        githubRepositoryFullName: 'AidanRao/test-project-1',
      },
      global: { plugins: [router] },
    })
    await wrapper.setProps({ open: true })
    await flushPromises()

    const links = [...document.body.querySelectorAll<HTMLAnchorElement>('.release-git-link')]
    expect(links).toHaveLength(4)
    expect(links.map(link => link.href)).toEqual([
      'https://github.com/AidanRao/test-project-1/tree/feature/current-deployment-with-a-long-branch-name',
      'https://github.com/AidanRao/test-project-1/commit/10368ee1234567890',
      'https://github.com/AidanRao/test-project-1/tree/main',
      'https://github.com/AidanRao/test-project-1/commit/6f49e571234567890',
    ])
    expect(document.body.querySelectorAll('.release-git-icon')).toHaveLength(4)
    expect(document.body.textContent).toContain(
      'Runtime state and image availability will be validated by the workflow',
    )
    expect(document.body.querySelector('.release-commit-message')?.textContent).toBe(
      longCommitMessage,
    )

    wrapper.unmount()
  })
})
