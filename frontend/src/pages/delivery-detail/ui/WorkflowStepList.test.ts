// @vitest-environment jsdom

import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import type { WorkflowNodeRun } from '@/entities/workflow'
import WorkflowStepList from './WorkflowStepList.vue'

function step(status: string): WorkflowNodeRun {
  return {
    id: 'build-image',
    key: 'build_image',
    kind: 'activity',
    status,
    input: {},
    output: {},
    dependencies: [],
    started_at: '2026-08-09T04:00:00Z',
    finished_at: status === 'Succeeded' ? '2026-08-09T04:00:03Z' : null,
    attempts: [],
  }
}

describe('WorkflowStepList', () => {
  it('opens a running node by default and renders its latest output', async () => {
    let output = 'first line\n'
    const wrapper = mount(WorkflowStepList, {
      props: {
        steps: [step('Running')],
        output: () => output,
        emptyText: 'No output',
      },
    })

    expect(wrapper.get('button').attributes('aria-expanded')).toBe('true')
    expect(wrapper.get('pre').text()).toContain('first line')

    output += 'latest line\n'
    await wrapper.setProps({ steps: [{ ...step('Running'), output: { updated: true } }] })
    expect(wrapper.get('pre').text()).toContain('latest line')

    await wrapper.setProps({ steps: [step('Succeeded')] })
    expect(wrapper.get('button').attributes('aria-expanded')).toBe('false')
    expect(wrapper.find('pre').exists()).toBe(false)
  })

  it('shows a completion check and duration on a finished node', () => {
    const wrapper = mount(WorkflowStepList, {
      props: {
        steps: [step('Succeeded')],
        output: () => '',
        emptyText: 'No output',
      },
    })

    expect(wrapper.text()).toContain('Build image')
    expect(wrapper.text()).toContain('3s')
    expect(wrapper.find('.workflow-step--succeeded').exists()).toBe(true)
    expect(wrapper.find('.lucide-check').exists()).toBe(true)
  })

  it('renders a waiting node with one circle icon', () => {
    const wrapper = mount(WorkflowStepList, {
      props: {
        steps: [step('Blocked')],
        output: () => '',
        emptyText: 'No output',
      },
    })

    expect(wrapper.findAll('.workflow-step__state .lucide-circle')).toHaveLength(1)
    expect(wrapper.find('.workflow-step__state .lucide-loader-circle').exists()).toBe(false)
  })
})
