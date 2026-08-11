// @vitest-environment jsdom

import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const { fetchDeliveryRecord, fetchDeliveryRecords } = vi.hoisted(() => ({
  fetchDeliveryRecord: vi.fn(),
  fetchDeliveryRecords: vi.fn(),
}))

vi.mock('@/entities/delivery', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/entities/delivery')>()
  return {
    ...actual,
    fetchDeliveryRecord,
    fetchDeliveryRecords,
  }
})

import type { DeliveryRecord, DeliveryRecordPage } from '@/entities/delivery'
import ServiceDeliveryPage from './ServiceDeliveryPage.vue'

function recordPage(item: DeliveryRecord): DeliveryRecordPage {
  return {
    items: [item],
    total: 1,
    page: 1,
    page_size: 10,
    facets: {
      branches: ['main'],
      environments: ['production', 'preview'],
      statuses: ['Ready', 'Error', 'Running', 'Pending', 'Canceled'],
    },
  }
}

function record(overrides: Partial<DeliveryRecord> = {}): DeliveryRecord {
  return {
    id: 'current-target',
    delivery_run_id: 'run-1',
    project_id: 'project-1',
    service_id: 'service-1',
    environment: 'production',
    status: 'Ready',
    duration_seconds: 8,
    source: {
      type: 'git',
      reference_type: 'branch',
      branch: 'main',
      commit_sha: 'abcdef1234567890',
      message: 'Keep this commit title',
      github_metadata: {
        github_user: { login: 'octocat', avatar_url: '', profile_url: '' },
        commit_author: { name: 'Octocat', email: '', username: 'octocat' },
      },
    },
    trigger_type: 'redeploy',
    source_delivery_target_id: '12345678-abcd-4321-abcd-1234567890ab',
    pushed_at: '2026-07-30T08:00:00Z',
    image_repository: 'registry.example/api',
    image_tag: 'release-1',
    image_digest: 'sha256:abc',
    error_message: '',
    ...overrides,
  }
}

async function mountTab(item: DeliveryRecord, configureFetch = true) {
  if (configureFetch) fetchDeliveryRecords.mockResolvedValue(recordPage(item))
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      {
        path: '/projects/:projectId/services/:serviceId/settings',
        name: 'service-settings',
        component: { template: '<div />' },
      },
      {
        path: '/delivery-records/:deliveryTargetId',
        name: 'delivery-detail',
        component: { template: '<div />' },
      },
      {
        path: '/image-registries/repositories/:repositoryId',
        name: 'image-repository-detail',
        component: { template: '<div />' },
      },
    ],
  })
  await router.push('/projects/project-1/services/service-1/settings?tab=general')
  await router.isReady()
  const wrapper = mount(ServiceDeliveryPage, {
    props: {
      projectId: 'project-1',
      serviceId: 'service-1',
      githubRepositoryFullName: 'acme/api',
      environmentStatuses: {},
    },
    global: {
      plugins: [router],
      stubs: {
        DeliveryAuthorPopover: true,
        DeliveryRedeployModal: true,
        DeliveryRollbackModal: true,
        UiMenu: { template: '<div><slot name="trigger" /><slot /></div>' },
        UiMenuItem: { template: '<button><slot /></button>' },
        UiMenuSeparator: true,
      },
    },
  })
  if (configureFetch) await flushPromises()
  return { router, wrapper }
}

beforeEach(() => {
  fetchDeliveryRecord.mockReset()
  fetchDeliveryRecords.mockReset()
})

describe('ServiceDeliveryPage', () => {
  it('shows five content-shaped rows until the first request settles', async () => {
    let resolveInitial: (value: DeliveryRecordPage) => void = () => {}
    fetchDeliveryRecords.mockReturnValueOnce(new Promise((resolve) => {
      resolveInitial = resolve
    }))
    const { wrapper } = await mountTab(record(), false)
    await flushPromises()

    expect(wrapper.findAll('.delivery-row--skeleton')).toHaveLength(5)
    expect(wrapper.find('.empty-state').exists()).toBe(false)
    expect(wrapper.get('.delivery-list').attributes('aria-busy')).toBe('true')

    resolveInitial(recordPage(record()))
    await flushPromises()

    expect(wrapper.find('.delivery-row--skeleton').exists()).toBe(false)
    expect(wrapper.get('.commit-message').text()).toBe('Keep this commit title')
    wrapper.unmount()
  })

  it('keeps committed rows visible while a filter refresh is pending', async () => {
    const item = record()
    let resolveRefresh: (value: DeliveryRecordPage) => void = () => {}
    fetchDeliveryRecords
      .mockResolvedValueOnce(recordPage(item))
      .mockReturnValueOnce(new Promise((resolve) => {
        resolveRefresh = resolve
      }))
    const { wrapper } = await mountTab(item, false)
    await flushPromises()

    await wrapper.get('button[aria-label="Filter by status"]').trigger('click')
    await flushPromises()
    const canceled = [...document.body.querySelectorAll<HTMLElement>(
      '[role="menuitemcheckbox"]',
    )].find(option => option.getAttribute('aria-label') === 'Canceled')
    canceled?.click()
    await flushPromises()

    expect(wrapper.get('.commit-message').text()).toBe('Keep this commit title')
    expect(wrapper.find('.delivery-row--skeleton').exists()).toBe(false)

    resolveRefresh(recordPage(item))
    await flushPromises()
    wrapper.unmount()
  })

  it('replaces redeploy Git metadata with a source deployment link', async () => {
    const { router, wrapper } = await mountTab(record())

    expect(wrapper.get('.commit-message').text()).toBe('Keep this commit title')
    expect(wrapper.findAll('a.git-link[target="_blank"]')).toHaveLength(0)
    const sourceLink = wrapper.get('a.delivery-source-meta')
    expect(sourceLink.text()).toContain('Redeploy of 12345678')
    expect(sourceLink.attributes('href')).toBe(
      '/delivery-records/12345678-abcd-4321-abcd-1234567890ab',
    )
    expect(sourceLink.attributes('title')).toContain(
      '12345678-abcd-4321-abcd-1234567890ab',
    )
    expect(sourceLink.findAll('.git-meta__icon')).toHaveLength(1)

    await sourceLink.trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.params.deliveryTargetId).toBe(
      '12345678-abcd-4321-abcd-1234567890ab',
    )
    wrapper.unmount()
  })

  it('keeps GitHub commit and branch links for push records', async () => {
    const { wrapper } = await mountTab(record({
      trigger_type: 'push',
      source_delivery_target_id: null,
    }))

    const gitLinks = wrapper.findAll('a.git-link[target="_blank"]')
    expect(gitLinks).toHaveLength(2)
    expect(wrapper.findAll('.git-meta__icon')).toHaveLength(2)
    expect(gitLinks[0].text()).toContain('main')
    expect(gitLinks[1].text()).toContain('abcdef1')
    expect(fetchDeliveryRecords).toHaveBeenCalledWith(
      'project-1',
      'service-1',
      expect.objectContaining({
        branches: [],
        environments: [],
        statuses: ['Ready', 'Error', 'Running', 'Pending'],
      }),
    )
    wrapper.unmount()
  })

  it('shows image name and tag without Git author metadata', async () => {
    const { wrapper } = await mountTab(record({
      trigger_type: 'manual',
      source_delivery_target_id: null,
      source: {
        type: 'image',
        repository_id: 'repository-1',
        repository: 'registry.example/acme/api',
        short_repository: 'api',
        tag: 'release-42',
        digest: 'sha256:abc',
      },
    }))

    expect(wrapper.get('.commit-message').text()).toBe('Deploy api:release-42')
    expect(wrapper.text()).toContain('api')
    expect(wrapper.text()).toContain('release-42')
    expect(wrapper.findComponent({ name: 'DeliveryAuthorPopover' }).exists()).toBe(false)
    expect(wrapper.get('a.git-link').attributes('href')).toBe(
      '/image-registries/repositories/repository-1',
    )
    wrapper.unmount()
  })

  it('reloads with the latest filters when a selection changes during a request', async () => {
    const item = record()
    let resolveInitial: (value: ReturnType<typeof recordPage>) => void = () => {}
    fetchDeliveryRecords
      .mockReturnValueOnce(new Promise((resolve) => {
        resolveInitial = resolve
      }))
      .mockResolvedValue(recordPage(item))
    const { wrapper } = await mountTab(item, false)
    await flushPromises()
    expect(fetchDeliveryRecords).toHaveBeenCalledTimes(1)

    await wrapper.get('button[aria-label="Filter by status"]').trigger('click')
    await flushPromises()
    const canceled = [...document.body.querySelectorAll<HTMLElement>(
      '[role="menuitemcheckbox"]',
    )].find(option => option.getAttribute('aria-label') === 'Canceled')
    expect(canceled).toBeDefined()
    canceled?.click()
    await flushPromises()

    resolveInitial(recordPage(item))
    await flushPromises()

    expect(fetchDeliveryRecords).toHaveBeenCalledTimes(2)
    expect(fetchDeliveryRecords).toHaveBeenLastCalledWith(
      'project-1',
      'service-1',
      expect.objectContaining({
        statuses: ['Ready', 'Error', 'Running', 'Pending', 'Canceled'],
      }),
    )
    wrapper.unmount()
  })
})
