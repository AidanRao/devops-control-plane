// @vitest-environment jsdom

import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const {
  createDeploymentRequest,
  fetchDeploymentCreationOptions,
  resolveDeploymentCodeReference,
  push,
} = vi.hoisted(() => ({
  createDeploymentRequest: vi.fn(),
  fetchDeploymentCreationOptions: vi.fn(),
  resolveDeploymentCodeReference: vi.fn(),
  push: vi.fn(),
}))

vi.mock('@/entities/deployment', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/entities/deployment')>(),
  createDeploymentRequest,
  fetchDeploymentCreationOptions,
  resolveDeploymentCodeReference,
}))
vi.mock('vue-router', () => ({
  useRouter: () => ({ push }),
}))

import CreateDeploymentModal from './CreateDeploymentModal.vue'

const UiModal = {
  name: 'UiModal',
  props: ['open'],
  emits: ['update:open'],
  template: '<div v-if="open"><slot /><slot name="footer" /></div>',
}
const UiButton = {
  name: 'UiButton',
  props: ['disabled'],
  emits: ['click'],
  template: '<button :disabled="disabled" @click="$emit(\'click\')"><slot /></button>',
}
const UiInput = {
  name: 'UiInput',
  props: ['modelValue'],
  emits: ['update:modelValue'],
  template: '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)">',
}
const UiSelect = {
  name: 'UiSelect',
  props: ['modelValue'],
  emits: ['update:modelValue'],
  template: '<div class="select-stub"><slot /></div>',
}

describe('CreateDeploymentModal', () => {
  beforeEach(() => {
    fetchDeploymentCreationOptions.mockReset()
    resolveDeploymentCodeReference.mockReset()
    createDeploymentRequest.mockReset()
    push.mockReset()
    fetchDeploymentCreationOptions.mockResolvedValue({
      git: {
        enabled: true,
        repository_full_name: 'acme/api',
        repository_url: 'https://github.com/acme/api',
        connected_at: '2026-07-30T07:00:00Z',
        suggested_branches: ['main'],
      },
      image: {
        repository_id: 'repository-1',
        repository: 'registry.example/acme/api',
        tags: [{ tag: 'latest', created_at: '2026-07-30T08:00:00Z' }],
      },
      environments: ['production', 'preview'],
    })
    resolveDeploymentCodeReference.mockResolvedValue({
      source: {
        type: 'branch',
        branch: 'main',
        commit_sha: 'a'.repeat(40),
        short_commit: 'aaaaaaa',
        message: 'feat: deploy',
      },
      environment: {
        mode: 'resolved',
        selected: 'production',
        candidates: ['production'],
      },
    })
  })

  it('loads options, resolves a suggested branch, and switches to image mode', async () => {
    const wrapper = mount(CreateDeploymentModal, {
      props: {
        open: false,
        projectId: 'project-1',
        serviceId: 'service-1',
        currentEnvironment: 'production',
      },
      global: {
        stubs: {
          UiModal,
          UiButton,
          UiInput,
          UiSelect,
          ElOption: { props: ['label', 'value'], template: '<div><slot /></div>' },
          UiEnvironmentBadge: { props: ['name'], template: '<span>{{ name }}</span>' },
          GitBranch: true,
          GitCommitHorizontal: true,
          Box: true,
          ExternalLink: true,
          CheckCircle2: true,
          AlertOctagon: true,
          Info: true,
          LoaderCircle: true,
        },
      },
    })

    await wrapper.setProps({ open: true })
    await flushPromises()
    expect(fetchDeploymentCreationOptions).toHaveBeenCalledWith('project-1', 'service-1')
    expect(wrapper.text()).toContain('acme/api')
    expect(wrapper.text()).toContain('Connected Jul 30, 2026')

    const branchButton = wrapper.findAll('button').find(button => button.text().includes('main'))
    await branchButton?.trigger('click')
    await flushPromises()
    expect(resolveDeploymentCodeReference).toHaveBeenCalledWith(
      'project-1',
      'service-1',
      'main',
    )
    expect(wrapper.text()).toContain('aaaaaaa')
    expect(wrapper.text()).toContain('Create production Deployment')

    const imageButton = wrapper.findAll('button')
      .find(button => button.text().includes('Container Image'))
    await imageButton?.trigger('click')
    expect(wrapper.text()).toContain('registry.example/acme/api')
    expect(wrapper.text()).toContain('latest')
    expect(wrapper.text()).toContain('07/30 16:00:00')
  })

  it('shows a structured skeleton while deployment options are pending', async () => {
    fetchDeploymentCreationOptions.mockReturnValueOnce(new Promise(() => {}))
    const wrapper = mount(CreateDeploymentModal, {
      props: {
        open: false,
        projectId: 'project-1',
        serviceId: 'service-1',
        currentEnvironment: 'production',
      },
      global: {
        stubs: {
          UiModal,
          UiButton,
          UiInput,
          UiSelect,
          ElOption: true,
          GitBranch: true,
          Box: true,
          LoaderCircle: true,
        },
      },
    })
    await wrapper.setProps({ open: true })
    await flushPromises()

    expect(wrapper.get('.deployment-options-skeleton').attributes('aria-busy')).toBe('true')
    expect(wrapper.findAll('.ui-skeleton').length).toBeGreaterThan(8)
    expect(wrapper.text()).not.toContain('Loading deployment options')
  })
})
